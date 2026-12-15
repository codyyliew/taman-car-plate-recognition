from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from backend.auth import hash_password
from backend.schema import User

PASSWORD = "correct horse battery"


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
