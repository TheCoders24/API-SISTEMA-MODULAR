"""Base inicial.

El esquema completo se crea con los scripts T-SQL de ``database/sqlserver/``.
Esta revisión sólo marca el punto de partida para migraciones futuras.
"""

from typing import Sequence, Union

from alembic import op  # noqa: F401

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # El esquema ya existe: fue creado por database/sqlserver/*.sql
    pass


def downgrade() -> None:
    pass
