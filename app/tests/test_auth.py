def test_register_success(client) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "parent@example.com", "password": "securepass"},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["email"] == "parent@example.com"
    assert payload["id"] == 1
    assert "created_at" in payload
    assert "hashed_password" not in payload
    assert "password" not in payload


def test_register_duplicate_email(client) -> None:
    credentials = {"email": "parent@example.com", "password": "securepass"}
    first = client.post("/api/v1/auth/register", json=credentials)
    second = client.post("/api/v1/auth/register", json=credentials)

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["detail"] == "Email already registered"


def test_register_invalid_password(client) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "parent@example.com", "password": "short"},
    )

    assert response.status_code == 422


def test_login_success(client) -> None:
    client.post(
        "/api/v1/auth/register",
        json={"email": "parent@example.com", "password": "securepass"},
    )

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "parent@example.com", "password": "securepass"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["token_type"] == "bearer"
    assert isinstance(payload["access_token"], str)
    assert payload["access_token"]


def test_login_wrong_password(client) -> None:
    client.post(
        "/api/v1/auth/register",
        json={"email": "parent@example.com", "password": "securepass"},
    )

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "parent@example.com", "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


def test_login_unknown_user(client) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "missing@example.com", "password": "securepass"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


def test_get_current_user(client) -> None:
    client.post(
        "/api/v1/auth/register",
        json={"email": "parent@example.com", "password": "securepass"},
    )
    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": "parent@example.com", "password": "securepass"},
    )
    token = login_response.json()["access_token"]

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "parent@example.com"


def test_oauth2_token_endpoint(client) -> None:
    client.post(
        "/api/v1/auth/register",
        json={"email": "parent@example.com", "password": "securepass"},
    )

    response = client.post(
        "/api/v1/auth/token",
        data={"username": "parent@example.com", "password": "securepass"},
    )

    assert response.status_code == 200
    token = response.json()["access_token"]

    me_response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_response.status_code == 200


def test_get_current_user_invalid_token(client) -> None:
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401
