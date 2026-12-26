"""Festivals and special days (2026-12-25, Shailesh). Plan:
`claude/mathpath-festivals-full-plan-dec25.md` in the project.

  * occasion_views      a person has seen that festival's cut scene, so it
                        opens by itself once for them, on whichever device.
  * occasion_settings   what an admin has changed about one festival in one
                        year (Users > Festivals): its dates, its wishes, and
                        whether it and its cut scene are on. No row: as planned.
  * occasion_switch     one row, "all": every festival off at once.
"""
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy import true as sa_true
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


class OccasionSetting(Base):
    __tablename__ = "occasion_settings"
    __table_args__ = (UniqueConstraint("occasion_key", "year", name="uq_occasion_setting"),)
    id = Column(String, primary_key=True, default=uuid_str)
    occasion_key = Column(String(40), nullable=False)
    year = Column(Integer, nullable=False)  # of its main day
    starts_at = Column(DateTime(timezone=True), nullable=False)
    main_from = Column(Date, nullable=False)
    main_to = Column(Date, nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=False)  # its last minute
    is_on = Column(Boolean, nullable=False, default=True, server_default=sa_true())
    scene_on = Column(Boolean, nullable=False, default=True, server_default=sa_true())
    # {"day": {"STUDENT": "..."}, "after": {...}}: only the wishes an admin wrote
    wishes_json = Column(Text, nullable=False, default="{}", server_default="{}")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    updated_by_user_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class OccasionSwitch(Base):
    __tablename__ = "occasion_switch"
    id = Column(String(20), primary_key=True)
    is_on = Column(Boolean, nullable=False, default=True, server_default=sa_true())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    updated_by_user_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
