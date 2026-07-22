from sqlalchemy import select
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User


def test_admin_stats_forbidden_for_regular_user(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.get("/api/v1/admin/stats", headers=auth_headers)
    assert response.status_code == 403


def test_admin_stats_success_for_admin(client: TestClient, db_session: Session) -> None:
    email = "admin@example.com"
    password = "securepass"
    client.post("/api/v1/auth/register", json={"email": email, "password": password})

    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    user.is_admin = True
    db_session.commit()

    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    response = client.get("/api/v1/admin/stats", headers=headers)
    assert response.status_code == 200
    payload = response.json()
    assert "total_documents" in payload
    assert payload["storage_mode"] in {"pgvector", "jsonb"}


def test_admin_login_page(client: TestClient) -> None:
    response = client.get("/admin/login")
    assert response.status_code == 200
    assert "Curator Login" in response.text
