"""Festivals and special days (2026-12-25, Shailesh). Plan:
`claude/mathpath-festival-wishes-scan-dec25.md` in the project.

  * occasion_views   a person has seen that day's cut scene, so it plays once
                     for them on the day, whichever device they use.
"""
from sqlalchemy import Column, Date, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.sql import func

from app.database import Base
from app.models.models import uuid_str


class OccasionView(Base):
    __tablename__ = "occasion_views"
    __table_args__ = (UniqueConstraint("user_id", "occasion_key", "day", name="uq_occasion_view"),)
    id = Column(String, primary_key=True, default=uuid_str)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    occasion_key = Column(String(40), nullable=False)
    day = Column(Date, nullable=False)  # the India day
    seen_at = Column(DateTime(timezone=True), server_default=func.now())
