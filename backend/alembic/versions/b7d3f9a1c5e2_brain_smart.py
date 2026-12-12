"""Brain Smart: content versions, items, settings, assignments, attempts, audit, bonus runs

Revision ID: b7d3f9a1c5e2
Revises: e4c7a9b2d6f1
Create Date: 2026-12-11 12:00:00.000000

2026-12-11 (Shailesh): MathPath Brain Smart, a short timed activity after each
DPS worksheet (see app/models/brain_smart.py). Nine new tables (the practice library's two added in phase 8); no
existing table changes. Production creates them at startup (Base.metadata.create_all);
this does it for an Alembic-managed database.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "b7d3f9a1c5e2"
down_revision: Union[str, Sequence[str], None] = "e4c7a9b2d6f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _Tables():
    from app.models.brain_smart import (
        BrainSmartAssignment,
        BrainSmartAttempt,
        BrainSmartAudit,
        BrainSmartBonusRun,
        BrainSmartContentVersion,
        BrainSmartItem,
        BrainSmartPracticeAnswer,
        BrainSmartPracticeItem,
        BrainSmartSetting,
    )

    # In foreign-key order.
    return [
        BrainSmartContentVersion.__table__,
        BrainSmartItem.__table__,
        BrainSmartSetting.__table__,
        BrainSmartAssignment.__table__,
        BrainSmartAttempt.__table__,
        BrainSmartAudit.__table__,
        BrainSmartBonusRun.__table__,
        BrainSmartPracticeItem.__table__,
        BrainSmartPracticeAnswer.__table__,
    ]


def upgrade() -> None:
    bind = op.get_bind()
    for table in _Tables():
        table.create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(_Tables()):
        table.drop(bind=bind, checkfirst=True)
