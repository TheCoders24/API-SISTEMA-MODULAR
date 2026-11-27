"""Pruebas de autenticación, API Keys y revocación de tokens."""

from fastapi.testclient import TestClient


def test_registro_devuelve_token_y_api_key(client: TestClient, usuario):
    token, api_key, email = usuario
    assert token
    assert api_key
    assert "@pytest-example.com" in email


def test_login_con_credenciales_incorrectas(client: TestClient):
    response = client.post(
        "/auth/login",
        json={"email": "nadie@pytest-example.com", "password": "incorrecta"},
    )
    assert response.status_code == 401


def test_api_key_valida(client: TestClient, usuario):
    _, api_key, _ = usuario
    response = client.get("/api-keys/validate", headers={"X-API-KEY": api_key})
    assert response.status_code == 200
    assert response.json()["is_active"] is True


def test_usuario_actual(client: TestClient, auth_headers):
    response = client.get("/auth/users", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["activo"] is True


def test_refresh_y_logout(client: TestClient, usuario):
    token, _, _ = usuario
    headers = {"Authorization": f"Bearer {token}"}

    refresh = client.post("/auth/refresh", headers=headers)
    assert refresh.status_code == 200
    nuevo = refresh.json()["access_token"]
    assert nuevo != token

    # El token anterior quedó revocado.
    assert client.get("/auth/users", headers=headers).status_code == 401
    headers_nuevos = {"Authorization": f"Bearer {nuevo}"}
    assert client.get("/auth/users", headers=headers_nuevos).status_code == 200

    assert client.post("/auth/logout", headers=headers_nuevos).status_code == 204
    assert client.get("/auth/users", headers=headers_nuevos).status_code == 401
