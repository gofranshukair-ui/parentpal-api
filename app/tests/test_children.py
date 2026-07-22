import pytest
from fastapi.testclient import TestClient

CHILD_PAYLOAD = {
    "name": "Ava",
    "age_months": 24,
    "preferences": {"language": "en", "bedtime": "19:30"},
    "development_focus_areas": ["language", "sleep"],
}


def test_create_child_profile(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.post(
        "/api/v1/children",
        json=CHILD_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["name"] == "Ava"
    assert payload["age_months"] == 24
    assert payload["preferences"]["language"] == "en"
    assert payload["development_focus_areas"] == ["language", "sleep"]
    assert payload["user_id"] == 1
    assert "id" in payload
    assert "created_at" in payload
    assert "updated_at" in payload


def test_list_child_profiles(client: TestClient, auth_headers: dict[str, str]) -> None:
    client.post("/api/v1/children", json=CHILD_PAYLOAD, headers=auth_headers)
    client.post(
        "/api/v1/children",
        json={**CHILD_PAYLOAD, "name": "Leo", "age_months": 36},
        headers=auth_headers,
    )

    response = client.get("/api/v1/children", headers=auth_headers)

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 2
    assert payload[0]["name"] == "Ava"
    assert payload[1]["name"] == "Leo"


def test_get_child_profile(client: TestClient, auth_headers: dict[str, str]) -> None:
    create_response = client.post(
        "/api/v1/children",
        json=CHILD_PAYLOAD,
        headers=auth_headers,
    )
    child_id = create_response.json()["id"]

    response = client.get(f"/api/v1/children/{child_id}", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["name"] == "Ava"


def test_get_child_profile_not_found(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.get("/api/v1/children/999", headers=auth_headers)
    assert response.status_code == 404


def test_get_child_profile_forbidden_for_other_user(
    client: TestClient,
    auth_headers: dict[str, str],
    other_user_headers: dict[str, str],
) -> None:
    create_response = client.post(
        "/api/v1/children",
        json=CHILD_PAYLOAD,
        headers=auth_headers,
    )
    child_id = create_response.json()["id"]

    response = client.get(f"/api/v1/children/{child_id}", headers=other_user_headers)
    assert response.status_code == 404


def test_patch_child_profile(client: TestClient, auth_headers: dict[str, str]) -> None:
    create_response = client.post(
        "/api/v1/children",
        json=CHILD_PAYLOAD,
        headers=auth_headers,
    )
    child_id = create_response.json()["id"]

    response = client.patch(
        f"/api/v1/children/{child_id}",
        json={
            "name": "Ava Marie",
            "age_months": 25,
            "development_focus_areas": ["language", "potty-training"],
        },
        headers=auth_headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "Ava Marie"
    assert payload["age_months"] == 25
    assert payload["development_focus_areas"] == ["language", "potty-training"]
    assert payload["preferences"]["language"] == "en"


def test_patch_child_profile_empty_body(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    create_response = client.post(
        "/api/v1/children",
        json=CHILD_PAYLOAD,
        headers=auth_headers,
    )
    child_id = create_response.json()["id"]

    response = client.patch(
        f"/api/v1/children/{child_id}",
        json={},
        headers=auth_headers,
    )
    assert response.status_code == 422


def test_delete_child_profile(client: TestClient, auth_headers: dict[str, str]) -> None:
    create_response = client.post(
        "/api/v1/children",
        json=CHILD_PAYLOAD,
        headers=auth_headers,
    )
    child_id = create_response.json()["id"]

    delete_response = client.delete(
        f"/api/v1/children/{child_id}",
        headers=auth_headers,
    )
    assert delete_response.status_code == 204

    get_response = client.get(f"/api/v1/children/{child_id}", headers=auth_headers)
    assert get_response.status_code == 404


def test_children_endpoints_require_auth(client: TestClient) -> None:
    response = client.get("/api/v1/children")
    assert response.status_code == 401
