# database/session.py
import os
<<<<<<< HEAD
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import AsyncAdaptedQueuePool

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:12345@localhost:5432/db_sistema_inventario_version2")

# Motor optimizado para alta concurrencia
engine = create_async_engine(
    DATABASE_URL,
    pool_size=20,           # Conexiones simultáneas
    max_overflow=10,        # Margen de seguridad
    pool_pre_ping=True,     # Evita "conexiones fantasma"
    echo=False              # Cambia a True solo para debuggear SQL
)

=======
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

# Cargar .env antes de leer DATABASE_URL (main.py importa este módulo antes
# de que Login/auth.py llame a load_dotenv()).
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

from ..core.config import settings

# Sin fallback: la configuración validada falla en arranque si faltan credenciales.
# `settings.database_url` escapa la password y aplica Encrypt/TrustServerCertificate.
DATABASE_URL = settings.database_url

# Motor optimizado para alta concurrencia
engine = create_async_engine(
    DATABASE_URL,
    pool_size=20,           # Conexiones simultáneas
    max_overflow=10,        # Margen de seguridad
    pool_pre_ping=True,     # Evita "conexiones fantasma"
    pool_recycle=1800,      # Recicla conexiones cada 30 min
    echo=False              # Cambia a True solo para debuggear SQL
)

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
# Fábrica de sesiones
async_session = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False
)

<<<<<<< HEAD
=======

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
# Dependencia para FastAPI
async def get_db():
    async with async_session() as session:
        yield session
<<<<<<< HEAD



"""
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv
import os

# Cargar variables de entorno (opcional)
load_dotenv()

# URL de conexión a PostgreSQL
DATABASE_URL = "postgresql+asyncpg://postgres:12345@localhost:5432/db_sistema_inventario_version2"
DATABASE = os.getenv("DATABASE_URL")

# Crear el motor asíncrono
engine = create_async_engine(DATABASE_URL, echo=True)

# Crear sessionmaker asíncrono (¡usa async_sessionmaker mejor que sessionmaker!)
async_session = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False
)

# Dependencia para usar en FastAPI
async def get_db() -> AsyncSession:
    async with async_session() as session:
        yield session
"""
=======
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
