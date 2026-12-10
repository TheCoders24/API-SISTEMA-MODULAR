from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from .session import async_session


class UnitOfWork:
    """Unidad de trabajo sobre la sesión SQL Server compartida.

    Uso:
        async with UnitOfWork() as uow:
            repositorio = ProductRepository(uow.session)
            ...
    El commit se hace automáticamente al salir sin excepción.
    """

    def __init__(self):
        self.session: AsyncSession | None = None

    async def __aenter__(self) -> "UnitOfWork":
        self.session = async_session()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type:
                await self.session.rollback()
            else:
                await self.session.commit()
        finally:
            await self.session.close()
            self.session = None

    @asynccontextmanager
    async def transaction(self):
        async with self as uow:
            yield uow
