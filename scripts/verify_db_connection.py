"""TAREA 1 — Verificación de conexión a SQL Server sin levantar la API.

Uso (desde la raíz del proyecto, con el venv activado):

    .venv\\Scripts\\python.exe scripts\\verify_db_connection.py

Salida esperada: ``SELECT 1 => 1`` y código de salida 0.
Nunca imprime la contraseña: solo el host, la BD y el usuario.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Any

import pyodbc

# Cargar .env exactamente igual que la aplicación.
BASE_DIR: Path = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BASE_DIR / ".env")

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger: logging.Logger = logging.getLogger("verify_db")


def construir_cadena() -> tuple[str, dict[str, str]]:
    """Arma la cadena ODBC desde variables de entorno (sin secretos en código).

    Returns:
        Tupla ``(cadena_odbc, datos_mostrables)`` para el log.
    """
    host: str = os.getenv("DB_HOST", "localhost")
    port: int = int(os.getenv("DB_PORT", "1433"))
    database: str = os.getenv("DB_NAME", "db_sistema_inventario")
    user: str = os.getenv("DB_USER", "inventario_app")
    password: str | None = os.getenv("DB_PASSWORD")
    driver: str = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")

    if not password:
        raise RuntimeError(
            "DB_PASSWORD no configurada. Defínela en .env o exporta la variable."
        )

    # llaves {} necesarias para el nombre del driver; TrustServerCertificate
    # es obligatorio con Driver 18 si el certificado es auto-firmado (dev).
    cadena: str = (
        f"DRIVER={{{driver}}};"
        f"SERVER={host},{port};"
        f"DATABASE={database};"
        f"UID={user};"
        f"PWD={password};"
        "Encrypt=yes;"
        "TrustServerCertificate=yes;"
        "Connection Timeout=5;"
    )
    datos: dict[str, str] = {
        "server": f"{host},{port}",
        "database": database,
        "user": user,
    }
    return cadena, datos


def verificar() -> int:
    """Ejecuta ``SELECT 1`` y devuelve el código de salida del proceso."""
    try:
        cadena, datos = construir_cadena()
        logger.info(
            "Conectando a %s / BD=%s / usuario=%s",
            datos["server"],
            datos["database"],
            datos["user"],
        )
        with pyodbc.connect(cadena, timeout=5) as conn:
            valor: Any = conn.execute("SELECT 1").fetchval()
        if valor != 1:
            logger.error("SELECT 1 devolvió %r (se esperaba 1)", valor)
            return 1
        logger.info("SELECT 1 => %s  [OK]", valor)
        return 0
    except pyodbc.Error as exc:
        sqlstate: str = getattr(exc, "args", [""])[0] if exc.args else "n/a"
        logger.error("Fallo ODBC [%s]: %s", sqlstate, exc)
        if "18456" in str(exc):
            logger.error(
                "Pista: error 18456 = login/contraseña. Revisa DB_PASSWORD en .env "
                "y ejecuta scripts/fix_sqlserver_login.sql como sa."
            )
        return 1
    except Exception as exc:  # noqa: BLE001 - script de diagnóstico de arranque
        logger.exception("Error inesperado: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(verificar())
