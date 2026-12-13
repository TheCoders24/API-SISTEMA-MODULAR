"""Pruebas de autenticación, API Keys y revocación de tokens."""

from fastapi.testclient import TestClient


def test_registro_devuelve_token_y_api_key(client: TestClient, usuario):
    token, refresh, api_key, email = usuario
    assert token
    assert refresh
    assert api_key
    assert "@pytest-example.com" in email


def test_login_con_credenciales_incorrectas(client: TestClient):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "nadie@pytest-example.com", "password": "incorrecta"},
    )
    assert response.status_code == 401


def test_api_key_valida(client: TestClient, usuario):
    _, _, api_key, _ = usuario
    response = client.get("/api/v1/api-keys/validate", headers={"X-API-KEY": api_key})
    assert response.status_code == 200
    assert response.json()["is_active"] is True


def test_usuario_actual(client: TestClient, auth_headers):
    response = client.get("/api/v1/auth/users", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["activo"] is True


def test_refresh_y_logout(client: TestClient, usuario):
    token, refresh, _, _ = usuario
    headers = {"Authorization": f"Bearer {token}"}

    refresco = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert refresco.status_code == 200, refresco.text
    datos = refresco.json()
    assert datos["access_token"] != token
    assert datos["refresh_token"] != refresh

    # El refresh anterior ya no sirve (rotación).
    reintento = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert reintento.status_code == 401

    headers_nuevos = {"Authorization": f"Bearer {datos['access_token']}"}
    assert client.get("/api/v1/auth/users", headers=headers_nuevos).status_code == 200

    salida = client.post(
        "/api/v1/auth/logout",
        headers=headers_nuevos,
        json={"refresh_token": datos["refresh_token"]},
    )
    assert salida.status_code == 204
    assert client.get("/api/v1/auth/users", headers=headers_nuevos).status_code == 401
    reintento2 = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": datos["refresh_token"]}
    )
    assert reintento2.status_code == 401


def test_logout_all(client: TestClient, usuario):
    token, _, _, _ = usuario
    headers = {"Authorization": f"Bearer {token}"}
    respuesta = client.post("/api/v1/auth/logout-all", headers=headers)
    assert respuesta.status_code == 204
    assert client.get("/api/v1/auth/users", headers=headers).status_code == 401
