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
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

load_dotenv()

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run  # noqa: E402


def _resolver_database_url() -> str:
    """Prioriza ``DATABASE_URL``; si falta, la arma con las variables ``DB_*``.

    La lógica vive en ``Settings.database_url`` (una sola fuente de verdad),
    así las pruebas y la app usan exactamente la misma configuración.
    """
    directa = os.getenv("DATABASE_URL")
    if directa:
        return directa

    from inventario.core.config import settings

    return settings.database_url


DATABASE_URL = _resolver_database_url()
URL = make_url(DATABASE_URL)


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
        """IF OBJECT_ID('dbo.idempotency_keys', 'U') IS NOT NULL
           DELETE FROM dbo.idempotency_keys""",
        "DELETE FROM dbo.observability_logs",
        "DELETE FROM dbo.security_alerts",
        "DELETE FROM dbo.detalle_pedidos_proveedores",
        "DELETE FROM dbo.pedidos_proveedores",
        "DELETE FROM dbo.movimientos",
        "DELETE FROM dbo.detalle_devoluciones",
        "DELETE FROM dbo.devoluciones",
        "DELETE FROM dbo.detalle_ventas",
        "DELETE FROM dbo.ventas",
        "DELETE FROM dbo.clientes",
    ]
    with conexion_pyodbc() as conn:
        cursor = conn.cursor()
        for sql in sentencias:
            cursor.execute(sql)


def reset_rate_limiter() -> None:
    """Vacía el rate limiter en memoria para aislar las pruebas.

    El middleware usa ventanas por proceso; sin reiniciarlas, los registros
    y logins de pruebas consecutivas agotan el tier ``auth`` (10/min).
    """
    from inventario.core.rate_limit import RateLimitMiddleware

    pila = getattr(run.app, "middleware_stack", None)
    visitados: set[int] = set()
    while pila is not None and id(pila) not in visitados:
        visitados.add(id(pila))
        if isinstance(pila, RateLimitMiddleware):
            pila._ventanas.clear()
            return
        pila = getattr(pila, "app", None)


@pytest.fixture(scope="module")
def client():
    limpiar_datos_prueba()
    with TestClient(run.app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(autouse=True)
def limpiar_entre_pruebas():
    reset_rate_limiter()
    limpiar_datos_prueba()
    yield
    limpiar_datos_prueba()
    reset_rate_limiter()


@pytest.fixture()
def usuario(client: TestClient):
    email = f"user_{uuid.uuid4().hex[:10]}@pytest-example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"nombre": "Usuario Test", "email": email, "password": "Password123!"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    return data["access_token"], data["refresh_token"], data["user"]["api_key"], email


@pytest.fixture()
def auth_headers(usuario):
    token, _, _, _ = usuario
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_headers(client: TestClient):
    """Usuario con rol admin: se crea por registro y se asigna el rol en BD."""
    import uuid

    email = f"admin_{uuid.uuid4().hex[:10]}@pytest-example.com"
    respuesta = client.post(
        "/api/v1/auth/register",
        json={"nombre": "Admin Test", "email": email, "password": "Password123!"},
    )
    assert respuesta.status_code == 201, respuesta.text
    user_id = respuesta.json()["user"]["id"]

    with conexion_pyodbc() as conn:
        conn.execute(
            """
            INSERT INTO dbo.usuarios_roles (usuario_id, rol_id)
            SELECT ?, id FROM dbo.roles WHERE nombre = N'admin'
            """,
            user_id,
        )

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}
