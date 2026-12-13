"""Prueba del límite de intentos de login."""

from fastapi.testclient import TestClient


def test_login_se_bloquea_tras_diez_intentos(client: TestClient):
    codigos = []
    for _ in range(12):
        respuesta = client.post(
            "/api/v1/auth/login",
            json={"email": "nadie@pytest-example.com", "password": "mala"},
        )
        codigos.append(respuesta.status_code)

    assert codigos[:10] == [401] * 10
    assert codigos[10:] == [429, 429]
