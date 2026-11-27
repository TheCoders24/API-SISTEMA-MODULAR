from typing import Any, Dict, List

from ..infrastructure.sqlserver.repository import SQLServerLogRepository


class LogQueryService:
    """Servicio de consultas avanzadas sobre el repositorio SQL Server."""

    def __init__(self, repository: SQLServerLogRepository):
        self.repository = repository

    async def get_user_timeline(
        self, user_id: str, days: int = 7
    ) -> Dict[str, Any]:
        timeline = await self.repository.get_user_timeline(user_id, days)
        return {
            "user_id": user_id,
            "period": f"{days}d",
            "timeline": timeline,
        }

    async def detect_brute_force_ongoing(
        self, threshold: int = 10
    ) -> List[Dict[str, Any]]:
        return await self.repository.detect_brute_force_ongoing(threshold)

    async def get_security_dashboard(self) -> Dict[str, Any]:
        return await self.repository.get_security_dashboard()

    async def get_stats(self, days: int = 7) -> Dict[str, Any]:
        return await self.repository.get_stats(days)

    async def get_alerts(
        self,
        severity: str = None,
        resolved: bool = False,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        return await self.repository.get_alerts(severity, resolved, limit)
