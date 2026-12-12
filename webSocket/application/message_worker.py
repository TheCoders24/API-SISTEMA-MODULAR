"""Worker event-driven: drena dbo.message_queue con locking, retries e idempotencia.

Reemplaza el polling residual del dispatcher para eventos de ventas/auditoría/stock.
Multi-instancia safe: claim atómico con UPDLOCK/READPAST/ROWLOCK.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import socket
import time
from datetime import datetime, timezone
from typing import Any

import sqlalchemy as sa

from ...core.cache import cache_manager
from ...core.config import settings
from ...core.metrics import (
    DISPATCHER_DISABLED,
    EVENT_PROCESSING_DURATION,
    MESSAGE_QUEUE_FAILED,
    MESSAGE_QUEUE_OLDEST_AGE,
    MESSAGE_QUEUE_PENDING,
    MESSAGE_QUEUE_PROCESSED,
    MESSAGE_QUEUE_ROWS,
    WORKER_BATCH_SIZE,
    WORKER_ERRORS,
    WORKER_LAST_SUCCESS,
    WORKER_RUNS,
)
from ...database.session import async_session
from ..infrastructure.websocket.manager import ws_manager

logger = logging.getLogger(__name__)

WORKER_NAME = "message_worker"
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _backoff_seconds(retry_count: int) -> int:
    # 2,4,8,16,32... capped at 300s
    return min(300, max(2, 2 ** max(1, retry_count)))


def _normalize_payload(raw: Any) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
            return {"value": parsed}
        except Exception:
            return {"raw": raw}
    return {"raw": raw}


async def _broadcast_event(row: dict) -> None:
    """Rutea evento a canales WS preservando compatibilidad con dispatcher legado."""
    payload = _normalize_payload(row.get("payload"))
    event_type = str(row.get("message_type") or payload.get("event_type") or payload.get("type") or "unknown")
    channel = str(row.get("channel") or "data_changes")

    # Publicar payload original al canal declarado (compatibilidad genérica/data_changes)
    await ws_manager.broadcast(channel, {"event_type": event_type, **payload})

    if event_type in {"ventas_insert", "venta.created", "nueva_venta"}:
        msg = {
            "type": "nueva_venta",
            "venta_id": payload.get("venta_id") or payload.get("id"),
            "total": float(payload.get("total") or 0),
            "fecha": payload.get("fecha"),
            "usuario_id": payload.get("usuario_id"),
            "timestamp": _utc_now_iso(),
        }
        for target in ("ventas", "dashboard"):
            if target != channel:
                await ws_manager.broadcast(target, msg)

    elif event_type in {"audit.logged", "auditoria"}:
        msg = {
            "type": "auditoria",
            "tabla": payload.get("entity_type") or payload.get("tabla"),
            "accion": payload.get("action") or payload.get("accion"),
            "id_registro": payload.get("entity_id") or payload.get("id_registro"),
            "usuario_nombre": payload.get("actor_id") or payload.get("usuario_nombre"),
            "fecha": payload.get("fecha"),
            "detalles": payload.get("detalles"),
            "timestamp": _utc_now_iso(),
        }
        # Enviar formato legado esperado por clientes de auditoría
        if channel == "auditoria":
            await ws_manager.broadcast("auditoria", msg)
        else:
            await ws_manager.broadcast("auditoria", msg)

    elif event_type in {"stock.updated", "stock_bajo", "stock.movement"}:
        prev = payload.get("previous_quantity")
        newq = payload.get("new_quantity", payload.get("stock"))
        delta = payload.get("delta")
        if delta is None and prev is not None and newq is not None:
            try:
                delta = int(newq) - int(prev)
            except Exception:
                delta = None
        msg = {
            "type": "stock_actualizado",
            "producto_id": payload.get("product_id") or payload.get("producto_id"),
            "nombre": payload.get("nombre"),
            "stock": newq,
            "previous_quantity": prev,
            "delta": delta,
            "stock_minimo": payload.get("stock_minimo"),
            "timestamp": _utc_now_iso(),
        }
        if channel != "inventario":
            await ws_manager.broadcast("inventario", msg)
        else:
            # canal original ya recibió payload; enviar también formato normalizado
            await ws_manager.broadcast("inventario", msg)

        is_low = payload.get("is_low_stock")
        try:
            stock_val = int(newq) if newq is not None else None
            min_val = int(payload.get("stock_minimo")) if payload.get("stock_minimo") is not None else None
        except Exception:
            stock_val, min_val = None, None
        if is_low is True or is_low == 1 or (stock_val is not None and min_val is not None and stock_val < min_val):
            alert = {
                "type": "stock_bajo",
                "producto_id": msg["producto_id"],
                "nombre": msg["nombre"],
                "stock": msg["stock"],
                "stock_minimo": msg["stock_minimo"],
                "timestamp": msg["timestamp"],
            }
            await ws_manager.broadcast("alertas", alert)


async def _claim_batch(session, batch_size: int, lease_seconds: int) -> list[dict]:
    sql = sa.text(
        """
        WITH cte AS (
            SELECT TOP (:batch) id
            FROM dbo.message_queue WITH (UPDLOCK, READPAST, ROWLOCK)
            WHERE (
                    status = N'pending'
                    OR (status = N'processing' AND locked_until < SYSUTCDATETIME())
                  )
              AND scheduled_for <= SYSUTCDATETIME()
            ORDER BY priority DESC, created_at ASC
        )
        UPDATE q
        SET status = N'processing',
            locked_until = DATEADD(SECOND, :lease, SYSUTCDATETIME()),
            locked_by = :worker
        OUTPUT INSERTED.id, INSERTED.message_id, INSERTED.event_id, INSERTED.channel,
               INSERTED.message_type, INSERTED.payload, INSERTED.retry_count,
               INSERTED.max_retries, INSERTED.idempotency_key
        FROM dbo.message_queue q
        INNER JOIN cte ON cte.id = q.id;
        """
    )
    try:
        res = await session.execute(sql, {"batch": batch_size, "lease": lease_seconds, "worker": WORKER_ID})
        rows = [dict(r) for r in res.mappings().all()]
        await session.commit()
        return rows
    except Exception:
        await session.rollback()
        # Compatibilidad con esquema pre-26 (sin columnas de locking/evento)
        legacy = sa.text(
            """
            SELECT TOP (:batch) id, message_id, channel, message_type, payload, retry_count
            FROM dbo.message_queue
            WHERE status = N'pending' AND scheduled_for <= SYSUTCDATETIME()
            ORDER BY priority DESC, created_at ASC
            """
        )
        res = await session.execute(legacy, {"batch": batch_size})
        rows = [dict(r) for r in res.mappings().all()]
        for r in rows:
            r["_legacy"] = True
        return rows


async def _mark_delivered(session, ids: list[int]) -> None:
    if not ids:
        return
    await session.execute(
        sa.text(
            """
            UPDATE dbo.message_queue
            SET status = N'delivered',
                delivered_at = SYSUTCDATETIME(),
                processed_at = SYSUTCDATETIME(),
                locked_until = NULL,
                locked_by = NULL,
                last_error = NULL
            WHERE id IN :ids
            """
        ).bindparams(sa.bindparam("ids", expanding=True)),
        {"ids": ids},
    )
    await session.commit()


async def _mark_retry_or_dead(session, row: dict, error: str) -> str:
    retry_count = int(row.get("retry_count") or 0) + 1
    max_retries = int(row.get("max_retries") or settings.EVENT_WORKER_MAX_RETRIES)
    terminal = retry_count >= max_retries
    status = "dead_letter" if terminal else "pending"
    delay = _backoff_seconds(retry_count)
    await session.execute(
        sa.text(
            """
            UPDATE dbo.message_queue
            SET status = :status,
                retry_count = :retry_count,
                last_error = :error,
                locked_until = NULL,
                locked_by = NULL,
                processed_at = CASE WHEN :terminal = 1 THEN SYSUTCDATETIME() ELSE processed_at END,
                scheduled_for = CASE WHEN :terminal = 1 THEN scheduled_for ELSE DATEADD(SECOND, :delay, SYSUTCDATETIME()) END
            WHERE id = :id
            """
        ),
        {
            "id": row["id"],
            "status": status,
            "retry_count": retry_count,
            "error": (error or "")[:4000],
            "terminal": 1 if terminal else 0,
            "delay": delay,
        },
    )
    await session.commit()
    return status


async def _refresh_queue_gauges(session) -> None:
    try:
        row = (
            await session.execute(
                sa.text(
                    """
                    SELECT
                        COUNT(*) AS total,
                        SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) AS pending,
                        MIN(CASE WHEN status='pending' THEN created_at END) AS oldest_pending
                    FROM dbo.message_queue
                    """
                )
            )
        ).mappings().first()
        if row:
            MESSAGE_QUEUE_ROWS.set(int(row["total"] or 0))
            MESSAGE_QUEUE_PENDING.set(int(row["pending"] or 0))
            oldest = row["oldest_pending"]
            if oldest is None:
                MESSAGE_QUEUE_OLDEST_AGE.set(0)
            else:
                age = (datetime.utcnow() - oldest).total_seconds()
                MESSAGE_QUEUE_OLDEST_AGE.set(max(0.0, age))
    except Exception:
        logger.debug("No se pudieron refrescar gauges de message_queue", exc_info=True)


async def _process_batch() -> int:
    batch_size = max(1, int(settings.EVENT_WORKER_BATCH_SIZE))
    lease = max(5, int(settings.EVENT_WORKER_LEASE_SECONDS))
    async with async_session() as session:
        rows = await _claim_batch(session, batch_size, lease)
        if not rows:
            await _refresh_queue_gauges(session)
            return 0

        delivered_ids: list[int] = []
        legacy_mode = any(r.get("_legacy") for r in rows)
        for row in rows:
            t0 = time.perf_counter()
            etype = str(row.get("message_type") or "unknown")
            try:
                await _broadcast_event(row)
                delivered_ids.append(int(row["id"]))
                MESSAGE_QUEUE_PROCESSED.labels(status="delivered").inc()
            except Exception as exc:
                logger.exception("Error procesando evento message_queue id=%s", row.get("id"))
                if row.get("_legacy"):
                    await session.execute(
                        sa.text("UPDATE dbo.message_queue SET status=N'failed' WHERE id=:id"),
                        {"id": row["id"]},
                    )
                    await session.commit()
                    final_status = "failed"
                else:
                    final_status = await _mark_retry_or_dead(session, row, str(exc))
                MESSAGE_QUEUE_FAILED.inc()
                MESSAGE_QUEUE_PROCESSED.labels(status=final_status).inc()
            finally:
                EVENT_PROCESSING_DURATION.labels(event_type=etype).observe(time.perf_counter() - t0)

        if delivered_ids:
            if legacy_mode:
                await session.execute(
                    sa.text(
                        "UPDATE dbo.message_queue SET status=N'delivered', delivered_at=SYSUTCDATETIME() WHERE id IN :ids"
                    ).bindparams(sa.bindparam("ids", expanding=True)),
                    {"ids": delivered_ids},
                )
                await session.commit()
            else:
                await _mark_delivered(session, delivered_ids)
        await _refresh_queue_gauges(session)
        if delivered_ids:
            await cache_manager.invalidate_prefix("dashboard:")
            await cache_manager.invalidate_prefix("metricas:")
        return len(rows)


async def message_worker(intervalo: float | None = None) -> None:
    interval = float(settings.EVENT_WORKER_INTERVAL if intervalo is None else intervalo)
    DISPATCHER_DISABLED.labels(dispatcher="notification_dispatcher").set(
        0 if settings.DISPATCHER_POLLING_ENABLED else 1
    )
    logger.info("Event worker iniciado id=%s interval=%ss batch=%s", WORKER_ID, interval, settings.EVENT_WORKER_BATCH_SIZE)
    while True:
        t0 = time.perf_counter()
        try:
            if not settings.EVENT_WORKER_ENABLED:
                await asyncio.sleep(interval)
                continue
            WORKER_RUNS.labels(worker=WORKER_NAME).inc()
            processed = await _process_batch()
            WORKER_BATCH_SIZE.labels(worker=WORKER_NAME).observe(processed)
            WORKER_LAST_SUCCESS.labels(worker=WORKER_NAME).set(time.time())
            if processed:
                logger.debug("Eventos procesados: %s", processed)
        except asyncio.CancelledError:
            logger.info("Event worker detenido")
            raise
        except Exception:
            WORKER_ERRORS.labels(worker=WORKER_NAME).inc()
            logger.exception("Error en event worker")
        finally:
            elapsed = time.perf_counter() - t0
            await asyncio.sleep(max(0.1, interval - min(elapsed, interval)))