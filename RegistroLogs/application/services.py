from ..infrastructure.repositories import BadAttemptRepository, BlockedIPRepository, LogRepository
from ...core.config import settings
import re

# Patrones con alta señal de inyección. Evitamos marcar palabras comunes
# ("OR", ";") que aparecen en textos/JSON legítimos.
SUSPICIOUS_PATTERN = re.compile(
    r"(union\s+select|select\s+.+\s+from|drop\s+table|alter\s+table"
    r"|insert\s+into|delete\s+from|update\s+.+\s+set"
    r"|--\s|/\*.+\*/|<script\b|javascript:"
    r"|\bor\b\s+\d+\s*=\s*\d+|\band\b\s+\d+\s*=\s*\d+)",
    re.IGNORECASE | re.DOTALL,
)

def is_suspicious(payload: str) -> bool:
    return bool(SUSPICIOUS_PATTERN.search(payload))

class LogService:
    def __init__(self):
        self.bad_attempt_repo = BadAttemptRepository()
        self.blocked_ip_repo = BlockedIPRepository()
        self.log_repo = LogRepository()

    async def register_attempt(
        self, ip: str, route: str, payload: str, motivo: str = "SQL Injection / XSS"
    ) -> None:
        """Registra un intento y bloquea la IP segun reglas configurables por entorno."""
        max_attempts = max(1, int(settings.SECURITY_MAX_ATTEMPTS))
        await self.bad_attempt_repo.increment(ip, route)
        attempts = await self.bad_attempt_repo.get_attempts(ip, route)
        if attempts >= max_attempts:
            await self.blocked_ip_repo.block(ip)

        await self.log_repo.save_suspicious(ip, route, payload, pattern=motivo)

    async def is_ip_blocked(self, ip: str) -> bool:
        return await self.blocked_ip_repo.is_blocked(ip)

    async def list_blocked_ips(self, limit: int = 200):
        return await self.blocked_ip_repo.list_blocked(limit=limit)

    async def unblock_ip(self, ip: str) -> int:
        removed = await self.blocked_ip_repo.unblock(ip)
        await self.bad_attempt_repo.clear(ip)
        return removed

    async def list_bad_attempts(self, limit: int = 200):
        return await self.bad_attempt_repo.list_attempts(limit=limit)

    async def clear_bad_attempts(self, ip: str | None = None) -> int:
        return await self.bad_attempt_repo.clear(ip)

    async def list_suspicious_logs(self, ip: str | None = None, limit: int = 100):
        return await self.log_repo.get_recent(ip=ip, limit=limit)
