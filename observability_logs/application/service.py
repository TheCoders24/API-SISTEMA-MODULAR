<<<<<<< HEAD
from typing import List, Optional
=======
import inspect
from typing import List

>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
from ..domain.entities import LogEntry
from ..domain.events import LogCreated


class ObservabilityLogService:
<<<<<<< HEAD
    """Servicio principal de logging - SIN LÓGICA DE NEGOCIO"""
    
    def __init__(self, repository, event_publisher=None):
        self.repository = repository
        self.event_publisher = event_publisher
    
    def write(self, log_entry: LogEntry) -> None:
        """Escribe un log y dispara evento"""
        # Guardar en repositorio
        saved_log = self.repository.save(log_entry)
        
        # Publicar evento si hay publisher
        if self.event_publisher:
            event = LogCreated(log_entry=saved_log)
            self.event_publisher.publish(event)
    
    def write_many(self, log_entries: List[LogEntry]) -> None:
        """Batch write para múltiples logs"""
        saved_logs = self.repository.save_many(log_entries)
        
        if self.event_publisher and saved_logs:
            for log in saved_logs:
                self.event_publisher.publish(LogCreated(log_entry=log))
=======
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
>>>>>>> 6fd4e844fc3bcdd902929f7c2c67f4154a1c6fa0
