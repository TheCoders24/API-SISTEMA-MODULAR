"""Pruebas de RBAC y scopes de API Key."""

import hashlib

from fastapi.testclient import TestClient

from conftest import conexion_pyodbc


def test_vendedor_puede_ver_stats_de_logs(client: TestClient, admin_headers):
    response = client.get("/api/v1/admin/logs/stats", headers=admin_headers)
    assert response.status_code == 200, response.text


def test_api_key_sin_scope_no_puede_crear_keys(client: TestClient, admin_headers, usuario):
    _, _, api_key, _ = usuario
    response = client.post(
        "/api/v1/api-keys/",
        headers={**admin_headers, "X-API-KEY": api_key},
        json={"user_id": "1"},
    )
    assert response.status_code == 403
    assert "permisos" in response.json()["detail"].lower()


def test_api_key_con_scope_puede_crear_keys(client: TestClient, admin_headers):
    clave = "clave-con-scope-de-prueba"
    hashed = hashlib.sha256(clave.encode()).hexdigest()
    with conexion_pyodbc() as conn:
        conn.execute(
            """
            INSERT INTO dbo.api_keys
                (user_id, hashed_key, permissions, expires_at)
            VALUES (1, ?, N'["manage:api_keys","admin"]', DATEADD(DAY, 1, SYSDATETIME()))
            """,
            hashed,
        )

    try:
        response = client.post(
            "/api/v1/api-keys/",
            headers={**admin_headers, "X-API-KEY": clave},
            json={"user_id": "1", "permissions": ["default"]},
        )
        assert response.status_code == 201, response.text
        assert response.json()["raw_key"]
    finally:
        with conexion_pyodbc() as conn:
            conn.execute("DELETE FROM dbo.api_keys WHERE hashed_key = ?", hashed)
