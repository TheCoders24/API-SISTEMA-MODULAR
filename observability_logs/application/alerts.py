# C:\Users\ALEXIS\Desktop\API-SISTEMA-MODULAR\observability_logs\application\alerts.py

<<<<<<< HEAD
from typing import List, Any, Callable
from datetime import datetime, timedelta
=======
import logging

from typing import List, Any, Callable

logger = logging.getLogger(__name__)
from datetime import datetime, timedelta, timezone
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
from collections import defaultdict
from dataclasses import dataclass
from ..domain.events import SecurityAlertTriggered  # ✅ CORRECTO



@dataclass
class AlertRule:
    """Regla para detectar comportamientos anómalos"""
    # 🔥 CORREGIDO: Orden correcto
    name: str  # ← SIN DEFAULT
    severity: str  # ← SIN DEFAULT
    condition: Callable  # ← SIN DEFAULT
    description: str = ""  # ← CON DEFAULT


class SecurityAlertService:
    """Servicio que analiza logs y dispara alertas - SIN NOTIFICADORES"""
    
    def __init__(self, log_repository):
        self.log_repo = log_repository
        self._setup_rules()
    
    def _setup_rules(self):
        self.rules = [
            AlertRule(
                name="BRUTE_FORCE_ATTACK",
                severity="CRITICAL",
                description="Múltiples intentos fallidos desde misma IP",
                condition=self._detect_brute_force
            ),
            AlertRule(
                name="PORT_SCAN_DETECTED",
                severity="HIGH",
                description="Acceso a múltiples endpoints en poco tiempo",
                condition=self._detect_port_scan
            ),
            AlertRule(
                name="UNUSUAL_HOURS_ACCESS",
                severity="MEDIUM",
                description="Acceso fuera de horario laboral",
                condition=self._detect_unusual_hours
            ),
            AlertRule(
                name="MULTIPLE_FAILURES",
                severity="HIGH",
                description="Múltiples fallos en diferentes servicios",
                condition=self._detect_multiple_failures
            )
        ]
    
    def _detect_brute_force(self, logs: List[Any]) -> bool:
        """+10 intentos fallidos en 1 minuto desde misma IP"""
        ip_failures = defaultdict(int)
<<<<<<< HEAD
        one_min_ago = datetime.utcnow() - timedelta(minutes=1)
=======
        one_min_ago = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
        
        for log in logs:
            if (hasattr(log, 'category') and log.category == "security" and
                hasattr(log, 'action') and "FAILED" in log.action and
                hasattr(log, 'timestamp') and log.timestamp > one_min_ago and
                hasattr(log, 'ip') and log.ip):
                ip_failures[log.ip] += 1
        
        return any(count >= 10 for count in ip_failures.values())
    
<<<<<<< HEAD
    def _detect_port_scan(self, logs: List[Any]) -> bool:
        """+20 endpoints diferentes en 30 segundos desde misma IP"""
        ip_endpoints = defaultdict(set)
        thirty_sec_ago = datetime.utcnow() - timedelta(seconds=30)
        
        for log in logs:
            if (hasattr(log, 'timestamp') and log.timestamp > thirty_sec_ago and
                hasattr(log, 'ip') and log.ip and
                hasattr(log, 'endpoint') and log.endpoint):
                ip_endpoints[log.ip].add(log.endpoint)
        
        return any(len(endpoints) >= 20 for endpoints in ip_endpoints.values())
=======
    # TAREA 6.2: rutas legítimas de la app. Navegar el frontend propio NO
    # debe disparar PORT_SCAN_DETECTED; solo cuentan rutas desconocidas/404.
    RUTAS_CONOCIDAS: tuple[str, ...] = (
        "/productos", "/proveedores", "/ventas", "/auth", "/health",
        "/reportes", "/websocket", "/metricas", "/categorias", "/inventario",
        "/docs", "/openapi.json", "/v1", "/v2", "/admin", "/api-keys",
        "/ws", "/monitoring", "/",
    )

    def _detect_port_scan(self, logs: List[Any]) -> bool:
        """Detecta sondeo real: muchas rutas DESCONOCIDAS o 404 en 30 s.

        Criterio anterior (20 endpoints cualquiera) daba falsos positivos con
        el propio frontend. Ahora se ignoran las rutas conocidas y solo se
        cuentan destinos que no pertenecen a la API.
        """
        ip_sospechosas: dict[str, set[str]] = defaultdict(set)
        treinta_seg_antes = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=30)

        for log in logs:
            endpoint: str = getattr(log, "endpoint", "") or ""
            marca = getattr(log, "timestamp", None)
            ip = getattr(log, "ip", None)
            codigo = getattr(log, "status_code", None) or getattr(log, "status", None)

            if not marca or marca <= treinta_seg_antes or not ip or not endpoint:
                continue
            if endpoint.startswith(self.RUTAS_CONOCIDAS) and codigo != 404:
                continue
            ip_sospechosas[ip].add(endpoint)

        return any(len(rutas) >= 8 for rutas in ip_sospechosas.values())
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
    
    def _detect_unusual_hours(self, logs: List[Any]) -> bool:
        """Acceso a admin fuera de horario (0-6)"""
        for log in logs:
            if (hasattr(log, 'category') and log.category == "authorization" and
                hasattr(log, 'action') and "ADMIN" in log.action and
                hasattr(log, 'timestamp') and log.timestamp):
                hour = log.timestamp.hour
                if hour < 6 or hour > 22:
                    return True
        return False
    
    def _detect_multiple_failures(self, logs: List[Any]) -> bool:
        """Usuario con +3 fallos en diferentes acciones"""
        user_failures = defaultdict(set)
<<<<<<< HEAD
        five_min_ago = datetime.utcnow() - timedelta(minutes=5)
=======
        five_min_ago = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=5)
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
        
        for log in logs:
            if (hasattr(log, 'category') and log.category == "security" and
                hasattr(log, 'action') and "FAILED" in log.action and
                hasattr(log, 'user_id') and log.user_id and
                hasattr(log, 'timestamp') and log.timestamp > five_min_ago):
                user_failures[log.user_id].add(log.action)
        
        return any(len(actions) >= 3 for actions in user_failures.values())
    
<<<<<<< HEAD
    def analyze_and_alert(self, timeframe_minutes: int = 5) -> List[SecurityAlertTriggered]:
        """Analiza logs recientes y muestra alertas en consola"""
        cutoff = datetime.utcnow() - timedelta(minutes=timeframe_minutes)
        recent_logs = self.log_repo.get_since(cutoff)
        
        alerts_triggered = []
        
        for rule in self.rules:
            if rule.condition(recent_logs):
=======
    async def analyze_and_alert(self, timeframe_minutes: int = 5) -> List[SecurityAlertTriggered]:
        """Analiza logs recientes, imprime y persiste cada alerta en SQL Server."""
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=timeframe_minutes)
        recent_logs = await self.log_repo.get_since(cutoff)

        alerts_triggered = []

        for rule in self.rules:
            if rule.condition(recent_logs):
                metadata = {
                    "rule": rule.name,
                    "description": rule.description,
                    "timeframe": f"{timeframe_minutes}min",
                    "total_logs_analyzed": len(recent_logs),
                }
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
                alert = SecurityAlertTriggered(
                    alert_type=rule.name,
                    severity=rule.severity,
                    log_entries=recent_logs[:5],  # Solo primeros 5 para no saturar
<<<<<<< HEAD
                    metadata={
                        "rule": rule.name,
                        "description": rule.description,
                        "timeframe": f"{timeframe_minutes}min",
                        "total_logs_analyzed": len(recent_logs)
                    }
                )
                alerts_triggered.append(alert)
                
                # 🖥️ SOLO CONSOLA - SIN SLACK, SIN EMAIL
                print(f"\n🚨 ALERTA [{rule.severity}]: {rule.name}")
                print(f"   📝 {rule.description}")
                print(f"   ⏱️  {timeframe_minutes}min - {len(recent_logs)} logs analizados")
        
=======
                    metadata=metadata,
                )
                alerts_triggered.append(alert)

                # Persistida en dbo.security_alerts y registrada en logs.
                logger.warning(
                    "ALERTA [%s]: %s | %s | %s min, %s logs",
                    rule.severity, rule.name, rule.description,
                    timeframe_minutes, len(recent_logs),
                )

                await self.log_repo.save_alert({
                    "alert_type": rule.name,
                    "severity": rule.severity,
                    "description": rule.description,
                    "metadata": metadata,
                    "is_resolved": False,
                })

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
        return alerts_triggered