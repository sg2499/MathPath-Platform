"""Announcements on the dashboards (2026-12-16, Shailesh).

A poster an admin puts up for a while: the first is the Parent Referral
Program (20 Dec 2026 to 15 Jan 2027). Plan:
`claude/mathpath-announcements-referral-poster-scan-dec16.md` in the project.

  * announcements               one poster with its title, one line, up to
                                three key points, dates (India days), who sees
                                it, and whether it shows before it starts.
  * announcement_dismissals     a user's "Don't show again" for the student
                                spotlight, kept on the server so it holds on
                                every device.
"""
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy import true as sa_true
from sqlalchemy.sql import func

from app.database import Base
from app.models.models import uuid_str


class Announcement(Base):
    __tablename__ = "announcements"
    id = Column(String, primary_key=True, default=uuid_str)
    title = Column(String(120), nullable=False)
    tagline = Column(Text, nullable=True)
    # JSON list of up to three short key points, e.g. ["₹500 per admission"]
    points_json = Column(Text, nullable=False, default="[]")
    image_url = Column(Text, nullable=True)
    thumb_url = Column(Text, nullable=True)
    image_width = Column(Integer, nullable=True)
    image_height = Column(Integer, nullable=True)
    starts_on = Column(Date, nullable=False)
    ends_on = Column(Date, nullable=False)
    # Shown before it starts, as a teaser ("Starts 20 Dec").
    show_before_start = Column(Boolean, nullable=False, default=True, server_default=sa_true())
    # JSON list of STUDENT / TEACHER / ADMIN
    audiences_json = Column(Text, nullable=False, default='["STUDENT","TEACHER","ADMIN"]')
    is_active = Column(Boolean, nullable=False, default=True, server_default=sa_true())
    sort_order = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_by_user_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by_user_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class AnnouncementDismissal(Base):
    __tablename__ = "announcement_dismissals"
    __table_args__ = (UniqueConstraint("announcement_id", "user_id", name="uq_announcement_dismissal"),)
    id = Column(String, primary_key=True, default=uuid_str)
    announcement_id = Column(String, ForeignKey("announcements.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
