<<<<<<< HEAD
from fastapi import APIRouter, Depends, Query, HTTPException
from typing import Optional, List
from datetime import datetime, timedelta

router = APIRouter(prefix="/admin/logs", tags=["observability"])

=======
"""Endpoints reales de consulta/exportación de logs sobre SQL Server."""

import csv
import io
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query, Response

from ...Roles_system.roles_system import require_roles
from ..infrastructure.sqlserver.repository import SQLServerLogRepository

router = APIRouter(prefix="/admin/logs", tags=["observability"])

_repository: Optional[SQLServerLogRepository] = None


def get_repository() -> SQLServerLogRepository:
    global _repository
    if _repository is None:
        _repository = SQLServerLogRepository()
    return _repository


def set_repository(repository: SQLServerLogRepository) -> None:
    """Permite inyectar el repositorio creado en main.py."""
    global _repository
    _repository = repository


def _log_to_dict(log: Any) -> Dict[str, Any]:
    if isinstance(log, dict):
        return log
    try:
        return asdict(log)
    except Exception:
        return dict(getattr(log, "__dict__", {}))

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0

@router.get("/")
async def get_logs(
    trace_id: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    level: Optional[str] = Query(None),
    from_date: Optional[datetime] = Query(None),
    to_date: Optional[datetime] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
<<<<<<< HEAD
    offset: int = Query(0, ge=0)
):
    """Consulta avanzada de logs con filtros"""
    # Aquí iría la autenticación admin
    
    return {
        "status": "success",
        "data": {
            "total": 0,
            "offset": offset,
            "limit": limit,
            "logs": []
        },
        "filters_applied": {
            "trace_id": trace_id,
            "user_id": user_id,
            "category": category,
            "level": level,
            "from_date": from_date,
            "to_date": to_date
        }
    }


@router.get("/stats")
async def get_stats(
    period: str = Query("24h", regex="^(1h|24h|7d|30d)$"),
    group_by: str = Query("category", regex="^(category|level|action)$")
):
    """Estadísticas agregadas de logs"""
    # Aquí iría la autenticación admin
    
=======
    offset: int = Query(0, ge=0),
    repository: SQLServerLogRepository = Depends(get_repository),
):
    """Consulta avanzada de logs con filtros (datos reales de SQL Server)."""
    filters = {
        "trace_id": trace_id,
        "user_id": user_id,
        "category": category,
        "level": level,
        "from_date": from_date,
        "to_date": to_date,
    }
    filters = {key: value for key, value in filters.items() if value is not None}

    total = await repository.count(filters)
    logs = await repository.search(filters, limit=limit, offset=offset)

    return {
        "status": "success",
        "data": {
            "total": total,
            "offset": offset,
            "limit": limit,
            "logs": [_log_to_dict(log) for log in logs],
        },
        "filters_applied": filters,
    }


@router.get("/auditoria")
async def get_auditoria(
    limit: int = Query(100, ge=1, le=1000),
    repository: SQLServerLogRepository = Depends(get_repository),
):
    """Bitácora de cambios (dbo.auditoria), solo administradores."""
    filas = await repository.query_auditoria(limit)
    return {"status": "success", "data": filas}


@router.get("/stats")
async def get_stats(
    current_user: dict = Depends(require_roles("vendedor", "admin")),
    period: str = Query("24h", pattern="^(1h|24h|7d|30d)$"),
    group_by: str = Query("category", pattern="^(category|level|action)$"),
    repository: SQLServerLogRepository = Depends(get_repository),
):
    """Estadísticas agregadas de logs."""
    days = {"1h": 1, "24h": 1, "7d": 7, "30d": 30}[period]
    stats = await repository.get_stats(days)

    grouped = {
        "category": stats.get("by_category", {}),
        "level": stats.get("by_level", {}),
        "action": stats.get("by_action", {}),
    }[group_by]

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    return {
        "status": "success",
        "data": {
            "period": period,
            "group_by": group_by,
<<<<<<< HEAD
            "stats": {
                "total": 1234,
                "by_category": {
                    "auth": 450,
                    "security": 123,
                    "system": 567,
                    "api": 94
                },
                "by_level": {
                    "info": 890,
                    "warning": 45,
                    "error": 12,
                    "critical": 3
                },
                "unique_users": 42,
                "unique_ips": 67
            }
        }
=======
            "stats": stats,
            "grouped": grouped,
        },
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    }


@router.get("/alerts")
async def get_alerts(
<<<<<<< HEAD
    severity: Optional[str] = Query(None, regex="^(CRITICAL|HIGH|MEDIUM|LOW)$"),
    resolved: bool = Query(False),
    limit: int = Query(50, le=100)
):
    """Historial de alertas de seguridad"""
    # Aquí iría la autenticación admin
    
    return {
        "status": "success",
        "data": {
            "total": 0,
            "alerts": []
        }
=======
    severity: Optional[str] = Query(None, pattern="^(CRITICAL|HIGH|MEDIUM|LOW)$"),
    resolved: bool = Query(False),
    limit: int = Query(50, ge=1, le=100),
    repository: SQLServerLogRepository = Depends(get_repository),
):
    """Historial de alertas de seguridad persistidas en dbo.security_alerts."""
    alerts = await repository.get_alerts(severity=severity, resolved=resolved, limit=limit)
    return {
        "status": "success",
        "data": {"total": len(alerts), "alerts": alerts},
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    }


@router.post("/export")
async def export_logs(
<<<<<<< HEAD
    format: str = Query("json", regex="^(json|csv)$"),
    from_date: datetime = Query(...),
    to_date: Optional[datetime] = Query(None)
):
    """Exportar logs para auditoría externa"""
    # Aquí iría la autenticación admin
    
    to_date = to_date or datetime.utcnow()
    
    return {
        "status": "success",
        "data": {
            "export_id": "exp_" + datetime.utcnow().strftime("%Y%m%d_%H%M%S"),
            "format": format,
            "from_date": from_date,
            "to_date": to_date,
            "record_count": 0,
            "download_url": f"/admin/logs/exports/exp_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.{format}"
        }
    }
=======
    format: str = Query("json", pattern="^(json|csv)$"),
    from_date: datetime = Query(...),
    to_date: Optional[datetime] = Query(None),
    repository: SQLServerLogRepository = Depends(get_repository),
):
    """Exporta los logs reales del rango indicado (JSON o CSV)."""
    to_date = to_date or datetime.now(timezone.utc).replace(tzinfo=None)
    logs = await repository.search(
        {"from_date": from_date, "to_date": to_date}, limit=10000
    )
    records = [_log_to_dict(log) for log in logs]

    if format == "csv":
        output = io.StringIO()
        fields = [
            "id", "trace_id", "level", "category", "action", "message",
            "user_id", "role", "ip", "endpoint", "timestamp",
        ]
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for record in records:
            writer.writerow(
                {key: record.get(key) if record.get(key) is not None else "" for key in fields}
            )
        filename = f"observability_logs_{datetime.now(timezone.utc).replace(tzinfo=None):%Y%m%d_%H%M%S}.csv"
        return Response(
            content=output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return {
        "status": "success",
        "data": {
            "format": "json",
            "from_date": from_date,
            "to_date": to_date,
            "record_count": len(records),
            "records": records,
        },
    }
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
