from fastapi.testclient import TestClient

from services.api.app.main import app
from services.api.app.auth import token_digest

client = TestClient(app)


def test_me_requires_login():
    response = client.get("/auth/me")
    assert response.status_code == 401


def test_logout_requires_login():
    response = client.post("/auth/logout")
    assert response.status_code == 401


def test_malformed_token_rejected_without_database():
    response = client.get(
        "/auth/me", headers={"Authorization": "Bearer invalid"}
    )
    assert response.status_code == 401


def test_short_password_rejected():
    response = client.post(
        "/auth/login",
        json={"email": "example@example.com", "password": "short"},
    )
    assert response.status_code == 422


def test_session_digest_is_not_raw_token():
    token = "example-session-token"
    assert token_digest(token) != token
    assert len(token_digest(token)) == 64
