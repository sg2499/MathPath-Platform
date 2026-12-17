"""Brain Smart: Master's MM-1 / MM-2 switched on their own

Revision ID: e5f7b3c9d1a2
Revises: d4e6a2b8c1f7
Create Date: 2026-12-17 10:30:00.000000

2026-12-17 (the client's guide, E4): admin controls availability by portal
level, Master band and centre. The level's everywhere row keeps each band's
switch; a missing value means the bands follow the level. Production adds
the column at startup (schema_migration.ensure_brain_smart_band_switches_column);
this does it for an Alembic-managed database.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e5f7b3c9d1a2"
down_revision: Union[str, Sequence[str], None] = "d4e6a2b8c1f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("brain_smart_settings", sa.Column("band_switches_json", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("brain_smart_settings", "band_switches_json")
