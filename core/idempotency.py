"""Idempotencia HTTP para POST críticos (ventas y pedidos).

Contrato:
- El cliente envía la cabecera ``Idempotency-Key`` (opcional).
- La clave se asocia al usuario (hash del ``Authorization``), método y ruta.
- La primera respuesta (status < 500) se persiste 24 h en SQL Server
  (``dbo.idempotency_keys``, ver ``database/sqlserver/18_idempotency.sql``).
- Si la tabla no existe o la BD no está disponible, se usa un almacén en
  memoria por proceso como respaldo (mejor esfuerzo, monoinstancia).
- Un reintento con la misma clave devuelve la respuesta almacenada con la
  cabecera ``Idempotency-Replayed: true``, sin volver a ejecutar la operación.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import datetime, timedelta, timezone

import sqlalchemy as sa
from fastapi import Request
from fastapi.responses import Response
from starlette.middleware.base import BaseHTTPMiddleware

logger: logging.Logger = logging.getLogger("inventario.idempotency")

# Rutas POST idempotentes (con y sin barra final: redirect_slashes=False).
RUTAS_IDEMPOTENTES: frozenset[str] = frozenset(
    {
        "/api/v1/ventas",
        "/api/v1/ventas/",
        "/api/v1/inventario/pedidos",
        "/api/v1/inventario/pedidos/",
    }
)

_TTL_HOURS: int = 24
_lock = asyncio.Lock()
# Estado del backend SQL: None = sin comprobar, True = tabla lista, False = usar memoria.
_tabla_sql: bool | None = None
_memoria: dict[str, tuple[int, str | None, str, datetime]] = {}


async def asegurar_tabla_idempotencia() -> bool:
    """Comprueba/crea ``dbo.idempotency_keys``.

    Devuelve ``True`` si el backend SQL está disponible. Si el usuario de BD
    no tiene permiso DDL y la tabla no existe, devuelve ``False`` (se usará
    el respaldo en memoria) sin repetir el intento en cada petición.
    """
    global _tabla_sql
    if _tabla_sql is not None:
        return _tabla_sql
    async with _lock:
        if _tabla_sql is not None:
            return _tabla_sql
        try:
            from ..database.session import async_session

            async with async_session() as session:
                await session.execute(
                    sa.text(
                        """
                        IF OBJECT_ID(N'dbo.idempotency_keys', N'U') IS NULL
                        BEGIN
                            CREATE TABLE dbo.idempotency_keys (
                                key_hash      CHAR(64)      NOT NULL PRIMARY KEY,
                                method        NVARCHAR(10)  NOT NULL,
                                path          NVARCHAR(255) NOT NULL,
                                status_code   INT           NOT NULL,
                                content_type  NVARCHAR(100) NULL,
                                response_body NVARCHAR(MAX) NOT NULL,
                                created_at    DATETIME2(0)  NOT NULL DEFAULT SYSDATETIME(),
                                expires_at    DATETIME2(0)  NOT NULL
                            );
                        END
                        """
                    )
                )
                await session.commit()
            _tabla_sql = True
        except Exception:
            logger.warning(
                "dbo.idempotency_keys no disponible; idempotencia en memoria. "
                "Aplica database/sqlserver/18_idempotency.sql para persistirla."
            )
            _tabla_sql = False
    return _tabla_sql


def _hash_clave(clave: str, request: Request) -> str:
    autorizacion = request.headers.get("authorization", "")
    material = f"{clave}|{request.method}|{request.url.path}|{autorizacion}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


async def _buscar_respuesta_sql(
    key_hash: str, ahora: datetime
) -> tuple[int, str | None, str] | None:
    from ..database.session import async_session

    async with async_session() as session:
        fila = (
            await session.execute(
                sa.text(
                    """
                    SELECT status_code, content_type, response_body
                    FROM dbo.idempotency_keys
                    WHERE key_hash = :key_hash AND expires_at > :ahora
                    """
                ),
                {"key_hash": key_hash, "ahora": ahora},
            )
        ).mappings().first()
    if fila is None:
        return None
    return int(fila["status_code"]), fila["content_type"], str(fila["response_body"])


async def _guardar_respuesta_sql(
    key_hash: str,
    request: Request,
    status_code: int,
    content_type: str | None,
    body: str,
    ahora: datetime,
) -> None:
    from ..database.session import async_session

    expira = ahora + timedelta(hours=_TTL_HOURS)
    async with async_session() as session:
        await session.execute(
            sa.text(
                """
                MERGE dbo.idempotency_keys WITH (HOLDLOCK) AS destino
                USING (SELECT :key_hash AS key_hash) AS origen
                ON destino.key_hash = origen.key_hash
                WHEN MATCHED AND destino.expires_at <= :ahora THEN UPDATE SET
                    method = :method,
                    path = :path,
                    status_code = :status_code,
                    content_type = :content_type,
                    response_body = :response_body,
                    created_at = :ahora,
                    expires_at = :expires_at
                WHEN NOT MATCHED THEN INSERT
                    (key_hash, method, path, status_code, content_type,
                     response_body, created_at, expires_at)
                VALUES
                    (:key_hash, :method, :path, :status_code, :content_type,
                     :response_body, :ahora, :expires_at);
                """
            ),
            {
                "key_hash": key_hash,
                "method": request.method,
                "path": request.url.path,
                "status_code": status_code,
                "content_type": content_type,
                "response_body": body,
                "ahora": ahora,
                "expires_at": expira,
            },
        )
        await session.commit()


def _buscar_respuesta_memoria(
    key_hash: str, ahora: datetime
) -> tuple[int, str | None, str] | None:
    for clave, (_, _, _, expira) in list(_memoria.items()):
        if expira <= ahora:
            _memoria.pop(clave, None)
    guardada = _memoria.get(key_hash)
    if guardada is None:
        return None
    return guardada[0], guardada[1], guardada[2]


def _guardar_respuesta_memoria(
    key_hash: str,
    status_code: int,
    content_type: str | None,
    body: str,
    ahora: datetime,
) -> None:
    _memoria[key_hash] = (
        status_code,
        content_type,
        body,
        ahora + timedelta(hours=_TTL_HOURS),
    )


class IdempotencyMiddleware(BaseHTTPMiddleware):
    """Reproduce respuestas para reintentos con la misma ``Idempotency-Key``."""

    async def dispatch(self, request: Request, call_next):
        if request.method != "POST" or request.url.path not in RUTAS_IDEMPOTENTES:
            return await call_next(request)

        clave = request.headers.get("idempotency-key")
        if not clave:
            return await call_next(request)

        key_hash = _hash_clave(clave, request)
        ahora = datetime.now(timezone.utc).replace(tzinfo=None)
        usa_sql = await asegurar_tabla_idempotencia()

        previa: tuple[int, str | None, str] | None = None
        if usa_sql:
            try:
                previa = await _buscar_respuesta_sql(key_hash, ahora)
            except Exception:
                logger.exception("Error consultando idempotencia en SQL; se omite")
                usa_sql = False
        if previa is None:
            previa = _buscar_respuesta_memoria(key_hash, ahora)

        if previa is not None:
            status_code, content_type, body = previa
            return Response(
                content=body,
                status_code=status_code,
                media_type=content_type,
                headers={"Idempotency-Replayed": "true"},
            )

        response = await call_next(request)
        if response.status_code >= 500:
            return response

        body_bytes = b"".join([chunk async for chunk in response.body_iterator])
        content_type = response.headers.get("content-type")
        body_text = body_bytes.decode("utf-8", errors="replace")

        _guardar_respuesta_memoria(
            key_hash, response.status_code, content_type, body_text, ahora
        )
        if usa_sql:
            try:
                await _guardar_respuesta_sql(
                    key_hash,
                    request,
                    response.status_code,
                    content_type,
                    body_text,
                    ahora,
                )
            except Exception:
                logger.exception("No se pudo persistir la respuesta idempotente en SQL")

        headers = {
            nombre: valor
            for nombre, valor in response.headers.items()
            if nombre.lower() != "content-length"
        }
        return Response(
            content=body_bytes,
            status_code=response.status_code,
            headers=headers,
            media_type=response.media_type,
        )
