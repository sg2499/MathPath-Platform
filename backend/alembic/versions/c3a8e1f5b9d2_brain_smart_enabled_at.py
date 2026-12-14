"""Brain Smart: when each switch was turned on

Revision ID: c3a8e1f5b9d2
Revises: b7d3f9a1c5e2
Create Date: 2026-12-15 00:30:00.000000

2026-12-15 (Shailesh): only a DPS first submitted at or after the switch-on
gets its Brain Smart activity. Production adds the column at startup
(ensure_brain_smart_enabled_at_column); this does it for an Alembic-managed
database.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c3a8e1f5b9d2"
down_revision: Union[str, Sequence[str], None] = "b7d3f9a1c5e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("brain_smart_settings", sa.Column("enabled_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE brain_smart_settings SET enabled_at = updated_at WHERE enabled AND enabled_at IS NULL")


def downgrade() -> None:
    op.drop_column("brain_smart_settings", "enabled_at")
