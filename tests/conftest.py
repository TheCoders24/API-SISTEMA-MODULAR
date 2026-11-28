"""

Fixtures compartidas para las pruebas de la API.

El cliente TestClient es de alcance de módulo para que todas las pruebas
compartan el mismo event loop (el engine async de aioodbc está ligado a él).
La limpieza se hace con pyodbc síncrono para no crear otros loops.

"""

import os
import sys
import uuid
from pathlib import Path

import pyodbc
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run  # noqa: E402

URL = make_url(
    os.getenv(
        "DATABASE_URL",
        "mssql+aioodbc://inventario_app:InventarioApp!2026@localhost:1433/db_sistema_inventario"
        "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=yes",
    )
)


def conexion_pyodbc():
    cadena = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={URL.host},{URL.port or 1433};"
        f"DATABASE={URL.database};UID={URL.username};PWD={URL.password};"
        "TrustServerCertificate=yes;Encrypt=no"
    )
    return pyodbc.connect(cadena, autocommit=True, timeout=30)


def limpiar_datos_prueba() -> None:
    sentencias = [
        """DELETE FROM dbo.api_keys WHERE user_id IN
           (SELECT id FROM dbo.usuarios WHERE email LIKE '%@pytest-example.com')""",
        "DELETE FROM dbo.usuarios WHERE email LIKE '%@pytest-example.com'",
        "DELETE FROM dbo.bad_attempts",
        "DELETE FROM dbo.blocked_ips",
        "DELETE FROM dbo.token_revocations",
        "DELETE FROM dbo.rate_limits",
        "DELETE FROM dbo.observability_logs",
        "DELETE FROM dbo.security_alerts",
    ]
    with conexion_pyodbc() as conn:
        cursor = conn.cursor()
        for sql in sentencias:
            cursor.execute(sql)


@pytest.fixture(scope="module")
def client():
    limpiar_datos_prueba()
    with TestClient(run.app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(autouse=True)
def limpiar_entre_pruebas():
    limpiar_datos_prueba()
    yield
    limpiar_datos_prueba()


@pytest.fixture()
def usuario(client: TestClient):
    email = f"user_{uuid.uuid4().hex[:10]}@pytest-example.com"
    response = client.post(
        "/auth/register",
        json={"nombre": "Usuario Test", "email": email, "password": "Password123!"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    return data["access_token"], data["refresh_token"], data["user"]["api_key"], email


@pytest.fixture()
def auth_headers(usuario):
    token, _, _, _ = usuario
    return {"Authorization": f"Bearer {token}"}
