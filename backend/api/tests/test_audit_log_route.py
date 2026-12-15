from fastapi.testclient import TestClient


def create_household(client: TestClient, unit: str) -> int:
    response = client.post("/households", json={"unit": unit})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_audit_log_lists_newest_first_with_before_and_after(committee_client: TestClient):
    household_id = create_household(committee_client, "E-1")
    committee_client.put(f"/households/{household_id}", json={"unit": "E-2"})
    response = committee_client.get("/audit-log", params={"entity_type": "households"})
    assert response.status_code == 200
    latest, first = response.json()
    assert (latest["action"], first["action"]) == ("update", "create")
    assert latest["entity_id"] == str(household_id)
    assert latest["before"]["unit"] == "E-1"
    assert latest["after"]["unit"] == "E-2"
    assert latest["actor_user_id"] is not None


def test_audit_log_filters_by_entity_and_pages_backwards(committee_client: TestClient):
    first_id = create_household(committee_client, "F-1")
    create_household(committee_client, "F-2")
    create_household(committee_client, "F-3")
    only_first = committee_client.get(
        "/audit-log", params={"entity_type": "households", "entity_id": str(first_id)}
    ).json()
    assert [entry["entity_id"] for entry in only_first] == [str(first_id)]
    page = committee_client.get("/audit-log", params={"entity_type": "households", "limit": 2})
    newest_two = page.json()
    older = committee_client.get(
        "/audit-log",
        params={"entity_type": "households", "before_id": newest_two[-1]["id"]},
    ).json()
    assert [entry["after"]["unit"] for entry in newest_two + older] == ["F-3", "F-2", "F-1"]


def test_audit_log_refuses_out_of_range_page_size(committee_client: TestClient):
    assert committee_client.get("/audit-log", params={"limit": 0}).status_code == 422
    assert committee_client.get("/audit-log", params={"limit": 501}).status_code == 422
