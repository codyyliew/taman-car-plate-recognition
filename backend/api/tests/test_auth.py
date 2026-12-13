import json
import re
import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from backend import auth_routes
from backend.api import create_app
from backend.auth import hash_password
from backend.create_committee import main as create_committee_main
from backend.schema import User, UserSession

PUBLIC_ROUTES = {("GET", "/healthz"), ("POST", "/auth/login"), ("POST", "/auth/accept-invite")}
GUARD_ROUTES = {("GET", "/auth/me"), ("POST", "/auth/logout")}
PASSWORD = "correct horse battery"


@pytest.fixture
def client(migrated_database: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("ADMIN_WEB_ORIGIN", "http://admin.test")
    with TestClient(create_app()) as test_client:
        yield test_client


def add_user(engine: Engine, email: str, role: str) -> int:
    with Session(engine) as database:
        user = User(
            email=email, display_name=email, role=role, password_hash=hash_password(PASSWORD)
        )
        database.add(user)
        database.commit()
        return user.id


def login(client: TestClient, email: str, password: str = PASSWORD) -> int:
    return client.post("/auth/login", json={"email": email, "password": password}).status_code


def signed_in_as(client: TestClient, engine: Engine, role: str) -> TestClient:
    add_user(engine, f"{role}@example.test", role)
    assert login(client, f"{role}@example.test") == 200
    return client


def every_route(client: TestClient) -> list[tuple[str, str]]:
    return [
        (method.upper(), re.sub(r"\{[^}]+\}", "1", path))
        for path, operations in client.app.openapi()["paths"].items()
        for method in operations
    ]


def invite(client: TestClient, email: str, role: str = "guard") -> str:
    response = client.post(
        "/users", json={"email": email, "display_name": "New Person", "role": role}
    )
    assert response.status_code == 201
    return response.json()["invite_url"].split("#token=")[1]


def test_every_non_public_route_rejects_unauthenticated_requests(client: TestClient):
    protected = [route for route in every_route(client) if route not in PUBLIC_ROUTES]
    assert ("POST", "/users") in protected
    for method, path in protected:
        assert client.request(method, path).status_code == 401, (method, path)


def test_guard_cannot_call_any_management_route(client: TestClient, migrated_database: Engine):
    guard = signed_in_as(client, migrated_database, "guard")
    management = [
        route for route in every_route(client) if route not in PUBLIC_ROUTES | GUARD_ROUTES
    ]
    assert ("POST", "/users") in management
    for method, path in management:
        assert guard.request(method, path, json={}).status_code == 403, (method, path)


def test_guard_cannot_invite_a_user(client: TestClient, migrated_database: Engine):
    guard = signed_in_as(client, migrated_database, "guard")
    response = guard.post(
        "/users", json={"email": "x@example.test", "display_name": "X", "role": "committee"}
    )
    assert response.status_code == 403
    with Session(migrated_database) as database:
        assert database.scalar(select(User).where(User.email == "x@example.test")) is None


def test_login_sets_session_and_me_returns_the_user(client: TestClient, migrated_database: Engine):
    add_user(migrated_database, "guard@example.test", "guard")
    response = client.post(
        "/auth/login", json={"email": " Guard@Example.test ", "password": PASSWORD}
    )
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    me = client.get("/auth/me").json()
    assert (me["email"], me["role"]) == ("guard@example.test", "guard")


def test_wrong_password_and_unknown_email_get_the_same_answer(
    client: TestClient, migrated_database: Engine
):
    add_user(migrated_database, "guard@example.test", "guard")
    wrong = client.post("/auth/login", json={"email": "guard@example.test", "password": "nope"})
    unknown = client.post("/auth/login", json={"email": "who@example.test", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert "set-cookie" not in wrong.headers


def test_logout_revokes_the_session(client: TestClient, migrated_database: Engine):
    signed_in_as(client, migrated_database, "guard")
    token = client.cookies["session"]
    assert client.post("/auth/logout").status_code == 204
    client.cookies.set("session", token)
    assert client.get("/auth/me").status_code == 401


def test_unknown_session_token_is_rejected(client: TestClient):
    client.cookies.set("session", "made-up")
    assert client.get("/auth/me").status_code == 401


def test_expired_session_is_rejected(client: TestClient, migrated_database: Engine):
    signed_in_as(client, migrated_database, "guard")
    with Session(migrated_database) as database:
        database.execute(
            update(UserSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        database.commit()
    assert client.get("/auth/me").status_code == 401


def test_disabled_user_loses_session_and_cannot_login(
    client: TestClient, migrated_database: Engine
):
    signed_in_as(client, migrated_database, "guard")
    with Session(migrated_database) as database:
        database.execute(update(User).values(disabled_at=datetime.now(UTC)))
        database.commit()
    assert client.get("/auth/me").status_code == 401
    assert login(client, "guard@example.test") == 401


def test_invited_user_sets_password_once_and_logs_in(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    token = invite(committee, "New@Example.test")
    assert login(client, "new@example.test") == 401
    accepted = client.post("/auth/accept-invite", json={"token": token, "password": PASSWORD})
    assert accepted.status_code == 204
    reused = client.post("/auth/accept-invite", json={"token": token, "password": "x" * 12})
    assert reused.status_code == 400
    assert login(client, "new@example.test") == 200
    assert client.get("/auth/me").json()["role"] == "guard"


def test_expired_invite_is_refused(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    token = invite(committee, "late@example.test")
    with Session(migrated_database) as database:
        database.execute(
            update(User).values(invite_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        database.commit()
    response = client.post("/auth/accept-invite", json={"token": token, "password": PASSWORD})
    assert response.status_code == 400


def test_short_password_is_refused_on_accept(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    token = invite(committee, "short@example.test")
    response = client.post("/auth/accept-invite", json={"token": token, "password": "short"})
    assert response.status_code == 422


def test_inviting_an_existing_email_conflicts(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    response = committee.post(
        "/users",
        json={"email": "COMMITTEE@example.test", "display_name": "Again", "role": "guard"},
    )
    assert response.status_code == 409


def test_invite_url_points_at_admin_web(client: TestClient, migrated_database: Engine):
    committee = signed_in_as(client, migrated_database, "committee")
    response = committee.post(
        "/users", json={"email": "g@example.test", "display_name": "G", "role": "guard"}
    )
    assert response.json()["invite_url"].startswith("http://admin.test/accept-invite#token=")


def test_create_committee_command_makes_an_account_that_can_log_in(
    client: TestClient, migrated_database: Engine
):
    create_committee_main(["Chair@Example.test", "Chair"], lambda: PASSWORD)
    assert login(client, "chair@example.test") == 200
    assert client.get("/auth/me").json()["role"] == "committee"
    assert invite(client, "guard2@example.test")


def test_unknown_email_still_runs_a_password_check(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    checked_hashes: list[str | None] = []

    def record_check(password_hash: str | None, password: str) -> bool:
        checked_hashes.append(password_hash)
        return False

    monkeypatch.setattr(auth_routes, "is_password_correct", record_check)
    assert login(client, "nobody@example.test") == 401
    assert checked_hashes == [None]


def post_escaped_json(client: TestClient, path: str, body: dict[str, str]) -> int:
    client_without_raise = TestClient(client.app, raise_server_exceptions=False)
    response = client_without_raise.post(
        path, content=json.dumps(body), headers={"content-type": "application/json"}
    )
    return response.status_code


@pytest.mark.parametrize("email", ["a\u0000b@example.test", "\ud800@example.test"])
def test_login_with_unstorable_email_is_refused_not_crashed(client: TestClient, email: str):
    assert post_escaped_json(client, "/auth/login", {"email": email, "password": "x"}) == 422


@pytest.mark.parametrize("text", ["a\u0000" * 12, "\ud800" * 12])
def test_accept_invite_with_unstorable_input_is_refused_not_crashed(client: TestClient, text: str):
    for body in ({"token": text, "password": PASSWORD}, {"token": "abc", "password": text}):
        assert post_escaped_json(client, "/auth/accept-invite", body) == 422


def post_concurrently(client: TestClient, path: str, bodies: list[dict[str, str]]) -> list[int]:
    statuses: list[int] = []

    def post(body: dict[str, str]) -> None:
        worker = TestClient(client.app, raise_server_exceptions=False)
        worker.cookies.update(client.cookies)
        statuses.append(worker.post(path, json=body).status_code)

    threads = [threading.Thread(target=post, args=(body,)) for body in bodies]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return sorted(statuses)


def test_concurrent_invites_for_one_email_create_one_user(
    client: TestClient, migrated_database: Engine
):
    committee = signed_in_as(client, migrated_database, "committee")
    body = {"email": "race@example.test", "display_name": "Race", "role": "guard"}
    assert post_concurrently(committee, "/users", [body] * 6) == [201] + [409] * 5


def test_invite_token_is_accepted_once_under_concurrency(
    client: TestClient, migrated_database: Engine
):
    committee = signed_in_as(client, migrated_database, "committee")
    token = invite(committee, "once@example.test")
    bodies = [{"token": token, "password": f"{PASSWORD} {attempt}"} for attempt in range(4)]
    assert post_concurrently(client, "/auth/accept-invite", bodies) == [204] + [400] * 3
