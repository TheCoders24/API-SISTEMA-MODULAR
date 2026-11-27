import inspect
from typing import List

from ..domain.entities import LogEntry
from ..domain.events import LogCreated


class ObservabilityLogService:
    """Servicio principal de logging - SIN LÓGICA DE NEGOCIO."""

    def __init__(self, repository, event_publisher=None):
        self.repository = repository
        self.event_publisher = event_publisher

    async def write(self, log_entry: LogEntry) -> LogEntry:
        """Escribe un log (async) y publica el evento si hay publisher."""
        saved_log = await self.repository.save(log_entry)
        await self._publish(saved_log)
        return saved_log

    async def write_many(self, log_entries: List[LogEntry]) -> List[LogEntry]:
        """Escritura en lote (async) y publicación de eventos."""
        saved_logs = await self.repository.save_many(log_entries)
        for log in saved_logs or []:
            await self._publish(log)
        return saved_logs

    async def _publish(self, log: LogEntry) -> None:
        if not self.event_publisher:
            return
        result = self.event_publisher.publish(LogCreated(log_entry=log))
        if inspect.isawaitable(result):
            await result
