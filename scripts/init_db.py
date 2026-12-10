"""Crea la base de datos SQL Server ejecutando los scripts T-SQL del proyecto.

Uso:
    python scripts/init_db.py
Variables (con defaults para docker-compose):
    MSSQL_HOST, MSSQL_PORT, MSSQL_USER, MSSQL_PASSWORD, MSSQL_DATABASE
"""

import os
import re
import sys
import time
from pathlib import Path

import pyodbc

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = [
    "database/sqlserver/00_create_database.sql",
    "database/sqlserver/01_schema.sql",
    "database/sqlserver/02_programmability.sql",
    "database/sqlserver/03_seed.sql",
    "database/sqlserver/05_integration.sql",
    "database/sqlserver/06_fixes.sql",
    "database/sqlserver/07_security.sql",
    "database/sqlserver/08_hardening.sql",
    "database/sqlserver/09_observability.sql",
    "database/sqlserver/10_monitoring.sql",
    "database/sqlserver/11_features.sql",
    "database/sqlserver/12_soft_delete.sql",
    "database/sqlserver/13_maintenance.sql",
    "database/sqlserver/14_indexes.sql",
    "database/sqlserver/15_inventory.sql",
    "database/sqlserver/16_commercial.sql",
    "database/sqlserver/17_scale.sql",
    "webSocket/infrastructure/database/triggers.sql",
    "database/sqlserver/15_reportes_generados.sql",
]

HOST = os.getenv("MSSQL_HOST", "localhost")
PORT = int(os.getenv("MSSQL_PORT", "1433"))
USER = os.getenv("MSSQL_USER", "sa")
PASSWORD = os.getenv("MSSQL_SA_PASSWORD") or os.getenv("MSSQL_PASSWORD")
if not PASSWORD:
    raise RuntimeError(
        "Define MSSQL_SA_PASSWORD (o MSSQL_PASSWORD) antes de ejecutar init_db.py"
    )
DATABASE = os.getenv("MSSQL_DATABASE", "db_sistema_inventario")


def conectar(base: str = "master"):
    cadena = (
        f"DRIVER={{ODBC Driver 18 for SQL Server}};"
        f"SERVER={HOST},{PORT};DATABASE={base};UID={USER};PWD={PASSWORD};"
        "TrustServerCertificate=yes;Encrypt=yes"
    )
    return pyodbc.connect(cadena, autocommit=True, timeout=30)


def esperar_sql_server() -> None:
    for intento in range(60):
        try:
            with conectar():
                return
        except pyodbc.Error:
            if intento == 59:
                raise
            time.sleep(2)


def ejecutar_script(ruta: Path) -> None:
    sql = ruta.read_text(encoding="utf-8-sig")
    lotes = [lote.strip() for lote in re.split(r"(?im)^\s*GO\s*$", sql) if lote.strip()]
    with conectar(DATABASE) as conn:
        cursor = conn.cursor()
        for lote in lotes:
            cursor.execute(lote)
            while cursor.nextset():
                pass
    print(f"OK: {ruta.relative_to(ROOT)}")


def main() -> int:
    esperar_sql_server()
    print(f"SQL Server listo en {HOST}:{PORT}")
    for relativo in SCRIPTS:
        ejecutar_script(ROOT / relativo)
    print("Base de datos creada correctamente.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
