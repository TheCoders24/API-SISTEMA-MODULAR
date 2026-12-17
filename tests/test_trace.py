"""Pruebas de trazabilidad: X-Request-ID en respuestas y errores RFC 7807."""

from fastapi.testclient import TestClient


def test_x_request_id_se_propaga_y_correlaciona(client: TestClient):
    ok = client.get("/health")
    assert ok.headers.get("X-Request-ID")

    personalizado = "trace-pytest-123456"
    error = client.get(
        "/api/v1/auth/users", headers={"X-Request-ID": personalizado}
    )
    assert error.status_code == 401
    assert error.headers.get("X-Request-ID") == personalizado
    assert error.json()["traceId"] == personalizado
