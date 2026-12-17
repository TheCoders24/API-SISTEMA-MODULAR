"""Prueba del backend SQL del rate limiter (ventana fija en dbo.rate_limits)."""

import uuid

import pytest
from conftest import DATABASE_URL
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool


@pytest.mark.asyncio
async def test_rate_limit_sql_bloquea_tras_el_maximo():
    from inventario.core.rate_limit import chequear_rate_limit_sql

    engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
    fabrica = async_sessionmaker(engine, expire_on_commit=False)
    clave = f"pytest:{uuid.uuid4().hex}"
    try:
        assert (
            await chequear_rate_limit_sql(
                clave, "pytest", 2, 60, session_factory=fabrica
            )
        )[0]
        assert (
            await chequear_rate_limit_sql(
                clave, "pytest", 2, 60, session_factory=fabrica
            )
        )[0]
        permitido, retry = await chequear_rate_limit_sql(
            clave, "pytest", 2, 60, session_factory=fabrica
        )
        assert permitido is False
        assert retry > 0
    finally:
        await engine.dispose()
