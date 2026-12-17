"""MathPath Brain Smart (2026-12-11, Shailesh; the client's responses of 26 Nov).

A short timed "brain" activity after each DPS worksheet: Sheet n follows DPS n
of the same lesson. Optional and fully separate from DPS marks, promotion,
assessments, coins and leaderboards.

- Content comes from the client's pack (backend/brain_smart/lesson_bank),
  imported as a numbered version. Only APPROVED items reach students.
- Each student's activity for a DPS is an assignment, frozen at the moment it
  is first opened: a later content version never changes it.
- Answer keys are only ever read on the server.
"""
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy import false as sa_false
from sqlalchemy.sql import func

from app.database import Base
from app.models.models import uuid_str


class BrainSmartContentVersion(Base):
    """One imported pack."""

    __tablename__ = "brain_smart_content_versions"
    id = Column(String, primary_key=True, default=uuid_str)
    version = Column(String(40), unique=True, nullable=False)
    schema_version = Column(Integer, nullable=False)
    pack_checksum = Column(String(64), nullable=False)
    files_json = Column(Text, nullable=False)
    item_count = Column(Integer, nullable=False, default=0)
    imported_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class BrainSmartItem(Base):
    """One activity of one content version: (band, lesson, sheet)."""

    __tablename__ = "brain_smart_items"
    id = Column(String, primary_key=True, default=uuid_str)
    version = Column(String(40), nullable=False, index=True)
    band = Column(String(20), nullable=False)  # the pack's level: YLP, PL-1 .. MM-2
    lesson_number = Column(Integer, nullable=False)
    sheet = Column(Integer, nullable=False)
    challenge_id = Column(String(160), nullable=False)
    format = Column(String(80), nullable=True)
    title = Column(String(200), nullable=False)
    skill = Column(String(120), nullable=True)
    duration_ms = Column(Integer, nullable=False)
    window_start_ms = Column(Integer, nullable=False)
    window_end_ms = Column(Integer, nullable=False)
    max_points = Column(Integer, nullable=False, default=1)
    public_json = Column(Text, nullable=False)
    key_json = Column(Text, nullable=False)  # server only
    # PENDING (not yet reviewed), APPROVED (students may get it), VOID.
    review_status = Column(String(20), nullable=False, default="PENDING", server_default="PENDING")
    reviewed_by_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    review_note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (
        UniqueConstraint("version", "band", "lesson_number", "sheet", name="uq_brain_smart_item_slot"),
        Index("ix_brain_smart_items_lookup", "band", "lesson_number", "sheet"),
    )


class BrainSmartPracticeItem(Base):
    """One question of the optional practice library (the updated pack's full
    A-Z alphabet per level and the science sets, with hints). Never scored;
    reviewed before students see it, like the activities."""

    __tablename__ = "brain_smart_practice_items"
    id = Column(String, primary_key=True, default=uuid_str)
    version = Column(String(40), nullable=False, index=True)
    band = Column(String(20), nullable=False)
    set_code = Column(String(40), nullable=False)  # AZ, SCIENCE, ...
    set_title = Column(String(120), nullable=False)
    item_code = Column(String(160), nullable=False)  # the pack's stable ID, e.g. az1:PL-2:A
    position = Column(Integer, nullable=False, default=0)
    label = Column(String(20), nullable=True)  # the letter for A-Z
    topic = Column(String(120), nullable=True)
    skill = Column(String(120), nullable=True)
    public_json = Column(Text, nullable=False)
    key_json = Column(Text, nullable=False)  # accepted answers, hint, explanation: server only
    review_status = Column(String(20), nullable=False, default="PENDING", server_default="PENDING")
    reviewed_by_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    review_note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (
        UniqueConstraint("version", "item_code", name="uq_brain_smart_practice_item"),
        Index("ix_brain_smart_practice_lookup", "band", "set_code"),
    )


class BrainSmartPracticeAnswer(Base):
    """A student's practice answers: right at least once, and how many tries.
    For the ticks on their practice page; never a score."""

    __tablename__ = "brain_smart_practice_answers"
    id = Column(String, primary_key=True, default=uuid_str)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    item_code = Column(String(160), nullable=False)
    tries = Column(Integer, nullable=False, default=0)
    right_at = Column(DateTime(timezone=True), nullable=True)
    last_at = Column(DateTime(timezone=True), nullable=False)
    __table_args__ = (UniqueConstraint("student_id", "item_code", name="uq_brain_smart_practice_answer"),)


class BrainSmartSetting(Base):
    """Brain Smart on or off for a portal level, at one centre or (centre_id
    null) everywhere. A centre's own row wins over the everywhere row. Extra
    seconds for the watch and answer phases are per level (centre null)."""

    __tablename__ = "brain_smart_settings"
    id = Column(String, primary_key=True, default=uuid_str)
    level_id = Column(String, ForeignKey("levels.id", ondelete="CASCADE"), nullable=False, index=True)
    centre_id = Column(String, ForeignKey("payment_centres.id", ondelete="CASCADE"), nullable=True, index=True)
    enabled = Column(Boolean, nullable=False, default=False, server_default=sa_false())
    extra_watch_ms = Column(Integer, nullable=False, default=0, server_default="0")
    extra_answer_ms = Column(Integer, nullable=False, default=0, server_default="0")
    # When this switch was last turned on (cleared when off). Only a DPS first
    # submitted at or after it gets an activity (Shailesh, 15 Dec 2026).
    enabled_at = Column(DateTime(timezone=True), nullable=True)
    # Master's two content bands on their own (the guide's E4, 17 Dec 2026),
    # on the level's everywhere row only: {"MM-2": {"on": false, "at": null}}.
    # A band with no entry follows the level; switched back on, only sheets
    # from then on get activities, as for the level.
    band_switches_json = Column(Text, nullable=True)
    updated_by_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (UniqueConstraint("level_id", "centre_id", name="uq_brain_smart_setting"),)


class BrainSmartAssignment(Base):
    """A student's Brain Smart activity for one DPS, frozen when first made."""

    __tablename__ = "brain_smart_assignments"
    id = Column(String, primary_key=True, default=uuid_str)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    level_id = Column(String, ForeignKey("levels.id"), nullable=False, index=True)
    lesson_id = Column(String, ForeignKey("lessons.id"), nullable=False, index=True)
    dps_id = Column(String, ForeignKey("dps.id"), nullable=False, index=True)
    level_code = Column(String(50), nullable=False)
    lesson_number = Column(Integer, nullable=False)
    dps_number = Column(Integer, nullable=False)
    band = Column(String(20), nullable=False)
    item_id = Column(String, ForeignKey("brain_smart_items.id"), nullable=False, index=True)
    version = Column(String(40), nullable=False)
    challenge_id = Column(String(160), nullable=False)
    title = Column(String(200), nullable=False)
    skill = Column(String(120), nullable=True)
    max_points = Column(Integer, nullable=False)
    duration_ms = Column(Integer, nullable=False)
    window_start_ms = Column(Integer, nullable=False)
    window_end_ms = Column(Integer, nullable=False)
    extra_watch_ms = Column(Integer, nullable=False, default=0)
    extra_answer_ms = Column(Integer, nullable=False, default=0)
    public_json = Column(Text, nullable=False)  # frozen copy (timings applied)
    key_json = Column(Text, nullable=False)  # frozen copy, server only
    unlocked_by_attempt_id = Column(String, ForeignKey("attempts.id", ondelete="SET NULL"), nullable=True)
    unlocked_at = Column(DateTime(timezone=True), nullable=False)
    # Scored tries the student may still start: 1, +1 after an interruption
    # (once), +1 per teacher reset.
    tries_granted = Column(Integer, nullable=False, default=1, server_default="1")
    auto_restart_used = Column(Boolean, nullable=False, default=False, server_default=sa_false())
    # Withdrawn by an admin (the activity was void for everyone who had it,
    # F7): shown as withdrawn, never counted, never playable again.
    withdrawn_at = Column(DateTime(timezone=True), nullable=True)
    withdrawn_reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (UniqueConstraint("student_id", "dps_id", name="uq_brain_smart_assignment"),)


class BrainSmartAttempt(Base):
    """One play. SCORED: the official try (the first valid one counts).
    PRACTICE: a replay, never counted."""

    __tablename__ = "brain_smart_attempts"
    id = Column(String, primary_key=True, default=uuid_str)
    assignment_id = Column(String, ForeignKey("brain_smart_assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(20), nullable=False)  # SCORED, PRACTICE
    # IN_PROGRESS, MARKED, INTERRUPTED (closed before marking; a restart was
    # given), VOID (set aside by a teacher reset or an admin correction).
    status = Column(String(20), nullable=False, default="IN_PROGRESS")
    started_at = Column(DateTime(timezone=True), nullable=False)
    answer_opens_at = Column(DateTime(timezone=True), nullable=False)
    deadline_at = Column(DateTime(timezone=True), nullable=False)
    responses_json = Column(Text, nullable=True)
    responses_saved_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    finish_reason = Column(String(20), nullable=True)  # SUBMITTED, TIME_UP
    points = Column(Float, nullable=True)
    max_points = Column(Integer, nullable=False)
    replaces_attempt_id = Column(String, ForeignKey("brain_smart_attempts.id"), nullable=True)
    void_reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class BrainSmartAudit(Base):
    """Teacher resets, admin corrections and voids: who, when, why, and the
    before and after."""

    __tablename__ = "brain_smart_audit"
    id = Column(String, primary_key=True, default=uuid_str)
    action = Column(String(30), nullable=False)  # RESET, ITEM_CORRECTED, ITEM_WITHDRAWN, ITEM_VOIDED, ITEM_APPROVED, ITEM_PENDING
    assignment_id = Column(String, ForeignKey("brain_smart_assignments.id", ondelete="SET NULL"), nullable=True, index=True)
    attempt_id = Column(String, ForeignKey("brain_smart_attempts.id", ondelete="SET NULL"), nullable=True)
    item_id = Column(String, ForeignKey("brain_smart_items.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    reason = Column(Text, nullable=True)
    before_json = Column(Text, nullable=True)
    after_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class BrainSmartBonusRun(Base):
    """One Number Quest play (optional bonus practice, PL-2 and above)."""

    __tablename__ = "brain_smart_bonus_runs"
    id = Column(String, primary_key=True, default=uuid_str)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    level_id = Column(String, ForeignKey("levels.id"), nullable=True)
    game = Column(String(40), nullable=False, default="NUMBER_QUEST")
    seed = Column(String(80), nullable=False)
    board_json = Column(Text, nullable=True)  # the numbers' places, made from the seed
    started_at = Column(DateTime(timezone=True), nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    taps_json = Column(Text, nullable=True)
    highest_in_order = Column(Integer, nullable=True)
    completion_ms = Column(Integer, nullable=True)
    status = Column(String(20), nullable=False, default="IN_PROGRESS")  # IN_PROGRESS, FINISHED
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
