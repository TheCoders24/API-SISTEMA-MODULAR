from ..infrastructure.repositories import BadAttemptRepository, BlockedIPRepository, LogRepository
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
        """Registra un intento y bloquea la IP tras 10 repeticiones.

        `motivo` distingue un ataque real de un simple error HTTP: antes todo
        se etiquetaba como "SQL Injection / XSS", generando falsos positivos.
        """
        await self.bad_attempt_repo.increment(ip, route)
        attempts = await self.bad_attempt_repo.get_attempts(ip, route)
        if attempts >= 10:
            await self.blocked_ip_repo.block(ip)

        await self.log_repo.save_suspicious(ip, route, payload, pattern=motivo)

    async def is_ip_blocked(self, ip: str) -> bool:
        return await self.blocked_ip_repo.is_blocked(ip)
