"""Assessments sat on paper: sitting mode and paper marks

Revision ID: e4c7a9b2d6f1
Revises: d8b2e6f4a1c9
Create Date: 2026-12-09 19:30:00.000000

2026-12-09 (Shailesh): a teacher can set an assessment to be sat on paper in
class and enter its marks by section, so every student keeps one consistent
history whether they sat it online or on paper.
assessment_assignments.sitting_mode and assessment_attempts.sitting_mode
(ONLINE / PAPER), with the paper marks, who recorded them, and the admin
correction history on the attempt. Production does the same at startup
(ensure_assessment_paper_marks_columns); this does it for an
Alembic-managed database.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e4c7a9b2d6f1"
down_revision: Union[str, Sequence[str], None] = "d8b2e6f4a1c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())

    def Has(table: str, column: str) -> bool:
        return column in {item["name"] for item in inspector.get_columns(table)}

    if "assessment_assignments" in tables and not Has("assessment_assignments", "sitting_mode"):
        op.add_column("assessment_assignments", sa.Column("sitting_mode", sa.String(length=20), nullable=False, server_default="ONLINE"))
    if "assessment_attempts" in tables:
        if not Has("assessment_attempts", "sitting_mode"):
            op.add_column("assessment_attempts", sa.Column("sitting_mode", sa.String(length=20), nullable=False, server_default="ONLINE"))
        if not Has("assessment_attempts", "paper_marks_json"):
            op.add_column("assessment_attempts", sa.Column("paper_marks_json", sa.Text(), nullable=True))
        if not Has("assessment_attempts", "recorded_by_user_id"):
            op.add_column("assessment_attempts", sa.Column("recorded_by_user_id", sa.String(), nullable=True))
        if not Has("assessment_attempts", "paper_history_json"):
            op.add_column("assessment_attempts", sa.Column("paper_history_json", sa.Text(), nullable=True))


def downgrade() -> None:
    for table, column in (
        ("assessment_attempts", "paper_history_json"),
        ("assessment_attempts", "recorded_by_user_id"),
        ("assessment_attempts", "paper_marks_json"),
        ("assessment_attempts", "sitting_mode"),
        ("assessment_assignments", "sitting_mode"),
    ):
        op.drop_column(table, column)
