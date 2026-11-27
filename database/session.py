# database/session.py
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

# Cargar .env antes de leer DATABASE_URL (main.py importa este módulo antes
# de que Login/auth.py llame a load_dotenv()).
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# SQL Server por defecto. Sobrescribe con DATABASE_URL en .env o en el entorno.
DEFAULT_DATABASE_URL = (
    "mssql+aioodbc://sa:ChangeMe!123@localhost:1433/db_sistema_inventario"
    "?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes"
)

DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)

# Motor optimizado para alta concurrencia
engine = create_async_engine(
    DATABASE_URL,
    pool_size=20,           # Conexiones simultáneas
    max_overflow=10,        # Margen de seguridad
    pool_pre_ping=True,     # Evita "conexiones fantasma"
    pool_recycle=1800,      # Recicla conexiones cada 30 min
    echo=False              # Cambia a True solo para debuggear SQL
)

# Fábrica de sesiones
async_session = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False
)


# Dependencia para FastAPI
async def get_db():
    async with async_session() as session:
        yield session
