import uuid
from sqlalchemy import false as sa_false
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


def uuid_str() -> str:
    return str(uuid.uuid4())

class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=uuid_str)
    full_name = Column(String(150), nullable=False)
    email = Column(String(150), unique=True, nullable=True)
    phone = Column(String(20), unique=True, nullable=True)
    photo_url = Column(Text, nullable=True)
    password_hash = Column(Text, nullable=False)
    password_changed_at = Column(DateTime(timezone=True), nullable=True)
    # Lightweight session-revocation mechanism (2026-07-21 security audit,
    # Phase 2): any access token issued (iat) before this timestamp is
    # rejected in get_current_user(), the same way password_changed_at
    # already invalidates old tokens on a password change. This lets an
    # admin (or the user themselves) force-logout every active session
    # without requiring a password reset first -- e.g. a suspected-stolen
    # device, or an admin responding to a compromised account report.
    session_invalidated_at = Column(DateTime(timezone=True), nullable=True)
    role = Column(String(30), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    last_active_at = Column(DateTime(timezone=True), nullable=True)
    # 2026-10-12 (Shailesh): last REAL interaction (a click, key, scroll or
    # touch reported by the browser, or any change request) -- unlike
    # last_active_at, background polling never moves it. Teacher and student
    # sessions end after 20 minutes without one (app/dependencies.py).
    last_interaction_at = Column(DateTime(timezone=True), nullable=True)
    # Optional TOTP-based 2FA (2026-07-21 security audit, Phase 2), currently
    # gated to ADMIN/SUPER_ADMIN in the API layer. totp_secret is only set
    # once setup is confirmed via a correct code (see routes_auth.py); a
    # pending/unconfirmed secret lives in totp_pending_secret so a user who
    # never finishes setup can't be locked into a half-configured state.
    # Backup codes are stored hashed (bcrypt, same as passwords), never
    # in plaintext.
    totp_secret = Column(Text, nullable=True)
    totp_pending_secret = Column(Text, nullable=True)
    totp_enabled = Column(Boolean, default=False, nullable=False)
    totp_backup_codes_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class UserTotpDevice(Base):
    """2026-11-28 (Shailesh): several authenticator apps on one login.

    The admins share one admin login. Each person adds their own phone here
    once (named, e.g. "Riya's phone"); a code from any active phone completes
    the 2FA step. A phone is only kept once a code from it has been entered
    (confirmed_at), and removing one keeps the row (removed_at) for history.
    The account's first authenticator (users.totp_secret) is copied in as
    the first row the first time it is needed."""

    __tablename__ = "user_totp_devices"
    id = Column(String, primary_key=True, default=uuid_str)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    label = Column(String(80), nullable=False)
    secret = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    confirmed_at = Column(DateTime(timezone=True), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    removed_at = Column(DateTime(timezone=True), nullable=True)


class Student(Base):
    __tablename__ = "students"
    id = Column(String, primary_key=True, default=uuid_str)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)

    # MathPath login and assignment mapping
    student_code = Column(String(50), unique=True, nullable=False)
    current_module_id = Column(String, ForeignKey("modules.id"), nullable=True, index=True)
    current_level_id = Column(String, ForeignKey("levels.id"), nullable=True, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    # 2026-10-14: demo / test accounts (MP-ST-001..009 on live). They can sign
    # in and be used as before, but are left out of every count, tracker,
    # leaderboard, readiness view, mock list, staff notification and bill --
    # see app/services/demo_students.py.
    is_demo = Column(Boolean, default=False, nullable=False, server_default=sa_false())

    # Student profile information
    custom_id = Column(String(80), unique=True, nullable=True)
    teacher = Column(String(150), nullable=True)
    teacher_id = Column(String, ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True, index=True)
    admission_date = Column(String(30), nullable=True)
    dob = Column(String(30), nullable=True)
    gender = Column(String(30), nullable=True)
    blood_group = Column(String(30), nullable=True)
    interest = Column(String(255), nullable=True)
    photo_url = Column(Text, nullable=True)
    signature_url = Column(Text, nullable=True)

    # Address and school information
    present_address = Column(Text, nullable=True)
    permanent_address = Column(Text, nullable=True)
    school_name = Column(String(255), nullable=True)
    school_area = Column(String(255), nullable=True)
    class_name = Column(String(50), nullable=True)
    section = Column(String(50), nullable=True)

    # Parent information
    father_name = Column(String(150), nullable=True)
    father_occupation = Column(String(150), nullable=True)
    father_mobile = Column(String(30), nullable=True)
    father_email = Column(String(150), nullable=True)
    father_whatsapp = Column(String(30), nullable=True)
    mother_name = Column(String(150), nullable=True)
    mother_occupation = Column(String(150), nullable=True)
    mother_mobile = Column(String(30), nullable=True)
    mother_email = Column(String(150), nullable=True)
    mother_whatsapp = Column(String(30), nullable=True)

    # Kept for backward compatibility with earlier Phase 2A builds
    parent_contact = Column(String(20), nullable=True)
    # 2026-10-08 (Payments): the centre the student attends (Rajarhat,
    # Laketown, Online), printed on their invoices and receipts. Nullable:
    # a student with no centre gets both addresses on their documents.
    centre_id = Column(String, ForeignKey("payment_centres.id", ondelete="SET NULL"), nullable=True, index=True)

    user = relationship("User")
    assigned_teacher = relationship("Teacher", foreign_keys=[teacher_id])

class Teacher(Base):
    __tablename__ = "teachers"
    id = Column(String, primary_key=True, default=uuid_str)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    teacher_code = Column(String(50), unique=True, nullable=False)
    designation = Column(String(120), nullable=True)
    subject_specialization = Column(String(150), nullable=True)
    qualification = Column(String(150), nullable=True)
    joining_date = Column(String(30), nullable=True)
    address = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    photo_url = Column(Text, nullable=True)
    signature_url = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    user = relationship("User")


class Batch(Base):
    __tablename__ = "batches"
    id = Column(String, primary_key=True, default=uuid_str)
    batch_name = Column(String(150), nullable=False)
    batch_code = Column(String(50), unique=True)
    teacher_id = Column(String, ForeignKey("teachers.id"), nullable=True, index=True)
    is_active = Column(Boolean, default=True, nullable=False)

class StudentBatch(Base):
    __tablename__ = "student_batches"
    id = Column(String, primary_key=True, default=uuid_str)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id = Column(String, ForeignKey("batches.id", ondelete="CASCADE"), nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    __table_args__ = (UniqueConstraint("student_id", "batch_id", name="uq_student_batch"),)

class Module(Base):
    __tablename__ = "modules"
    id = Column(String, primary_key=True, default=uuid_str)
    module_code = Column(String(20), unique=True, nullable=False)
    module_name = Column(String(150), nullable=False)
    description = Column(Text)
    display_order = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

class Level(Base):
    __tablename__ = "levels"
    id = Column(String, primary_key=True, default=uuid_str)
    module_id = Column(String, ForeignKey("modules.id", ondelete="CASCADE"), nullable=False, index=True)
    level_code = Column(String(50), nullable=False)
    level_name = Column(String(150), nullable=False)
    internal_level_number = Column(Integer)
    display_order = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    # 2026-08-14: single source of truth for "what level comes after this
    # one" -- kept in sync on every backend startup by
    # ensure_level_next_level_id_column() (schema_migration.py), which
    # auto-derives same-module sequencing and applies the 3 documented
    # cross-module overrides for the fixed enrollment paths (see
    # docs/project-memory/PRODUCT_RULES.md "Curriculum Progression Paths").
    # Nullable: null means "no next level yet" (e.g. end of curriculum).
    next_level_id = Column(String, ForeignKey("levels.id"), nullable=True)
    module = relationship("Module")
    __table_args__ = (UniqueConstraint("module_id", "level_code", name="uq_module_level"),)

class Lesson(Base):
    __tablename__ = "lessons"
    id = Column(String, primary_key=True, default=uuid_str)
    level_id = Column(String, ForeignKey("levels.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_number = Column(Integer, nullable=False)
    lesson_title = Column(String(255), nullable=False)
    description = Column(Text)
    display_order = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    level = relationship("Level")
    __table_args__ = (UniqueConstraint("level_id", "lesson_number", name="uq_level_lesson"),)

class DPS(Base):
    __tablename__ = "dps"
    id = Column(String, primary_key=True, default=uuid_str)
    lesson_id = Column(String, ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    dps_number = Column(Integer, nullable=False)
    dps_title = Column(String(255), nullable=False)
    default_question_count = Column(Integer, default=10, nullable=False)
    default_duration_seconds = Column(Integer, default=600, nullable=False)
    marks_per_question = Column(Float, default=1, nullable=False)
    label_style = Column(String(30), default="NUMERIC", nullable=False)
    answer_type = Column(String(30), default="MCQ", nullable=False)
    options_per_question = Column(Integer, default=4, nullable=False)
    layout_template = Column(String(100), default="VERTICAL_3_ROW_ADDLESS", nullable=False)
    publication_status = Column(String(30), default="DRAFT", nullable=False)
    last_preview_seed = Column(Text, nullable=True)
    published_seed = Column(Text, nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    published_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    lesson = relationship("Lesson")
    __table_args__ = (UniqueConstraint("lesson_id", "dps_number", name="uq_lesson_dps"),)

class DPSSection(Base):
    __tablename__ = "dps_sections"
    id = Column(String, primary_key=True, default=uuid_str)
    dps_id = Column(String, ForeignKey("dps.id", ondelete="CASCADE"), nullable=False, index=True)
    section_number = Column(Integer, default=1, nullable=False)
    section_title = Column(String(255))
    question_count = Column(Integer, default=10, nullable=False)
    concept_family = Column(String(100), nullable=False)
    operation_focus = Column(String(100))
    abacus_rule = Column(String(100))
    target_numbers_json = Column(Text)
    place_value = Column(String(50))
    digit_pattern = Column(String(100))
    rows_count = Column(Integer, default=3)
    difficulty = Column(String(50))
    allow_negative_operands = Column(Boolean, default=True, nullable=False)
    allow_negative_answer = Column(Boolean, default=False, nullable=False)
    generator_config_json = Column(Text)
    # Nullable on purpose: None means "inherit DPS.marks_per_question" (today's
    # behavior, unchanged for every existing section in every module). Only set
    # to a real value when a section needs to be scored differently from the
    # rest of its own DPS sheet -- e.g. IM's Concept Drill/Skill Stacker
    # sections, which only carry 2 questions each and are set to 5 marks so the
    # sheet's total marks come out whole. See seed_intermediate_module.py.
    marks_per_question = Column(Float, nullable=True)
    dps = relationship("DPS")
    __table_args__ = (UniqueConstraint("dps_id", "section_number", name="uq_dps_section"),)



class CompetitionMockExam(Base):
    __tablename__ = "competition_mock_exams"
    id = Column(String, primary_key=True, default=uuid_str)
    title = Column(String(255), nullable=False)
    mock_code = Column(String(80), nullable=True)
    module_id = Column(String, ForeignKey("modules.id", ondelete="CASCADE"), nullable=False, index=True)
    level_id = Column(String, ForeignKey("levels.id", ondelete="CASCADE"), nullable=False, index=True)
    competition_scope = Column(String(50), default="GENERAL", nullable=False)
    difficulty_band = Column(String(50), default="COMPETITION", nullable=False)
    total_questions = Column(Integer, nullable=False)
    total_marks = Column(Float, default=100, nullable=False)
    marks_per_question = Column(Float, default=1, nullable=False)
    duration_seconds = Column(Integer, nullable=False)
    status = Column(String(30), default="DRAFT", nullable=False)
    instructions = Column(Text, nullable=True)
    syllabus_coverage_json = Column(Text, nullable=True)
    generation_config_json = Column(Text, nullable=True)
    created_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    published_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    module = relationship("Module")
    level = relationship("Level")
    created_by = relationship("User", foreign_keys=[created_by_user_id])
    published_by = relationship("User", foreign_keys=[published_by_user_id])

    __table_args__ = (UniqueConstraint("level_id", "mock_code", name="uq_competition_mock_level_code"),)


class CompetitionMockQuestion(Base):
    __tablename__ = "competition_mock_questions"
    id = Column(String, primary_key=True, default=uuid_str)
    mock_exam_id = Column(String, ForeignKey("competition_mock_exams.id", ondelete="CASCADE"), nullable=False, index=True)
    section_number = Column(Integer, default=1, nullable=False)
    section_title = Column(String(255), nullable=True)
    question_number = Column(Integer, nullable=False)
    display_type = Column(String(50), default="VERTICAL", nullable=False)
    question_text = Column(Text, nullable=True)
    operands_json = Column(Text, nullable=True)
    operators_json = Column(Text, nullable=True)
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text, nullable=True)
    difficulty = Column(String(50), nullable=True)
    concept_family = Column(String(100), nullable=True)
    concept_tag = Column(String(100), nullable=True)
    source_type = Column(String(50), default="COMPETITION_MOCK_ENGINE", nullable=False)
    source_reference_id = Column(String, nullable=True)
    seed = Column(Text, nullable=True)
    marks = Column(Float, default=1, nullable=False)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    mock_exam = relationship("CompetitionMockExam")

    __table_args__ = (UniqueConstraint("mock_exam_id", "question_number", name="uq_competition_mock_question_number"),)


class CompetitionMockQuestionOption(Base):
    __tablename__ = "competition_mock_question_options"
    id = Column(String, primary_key=True, default=uuid_str)
    mock_question_id = Column(String, ForeignKey("competition_mock_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    option_label = Column(String(1), nullable=False)
    option_value = Column(Text, nullable=False)
    is_correct = Column(Boolean, default=False, nullable=False)
    display_order = Column(Integer, nullable=False)

    mock_question = relationship("CompetitionMockQuestion")

    __table_args__ = (UniqueConstraint("mock_question_id", "option_label", name="uq_competition_mock_option_label"),)


class CompetitionMockAssignment(Base):
    __tablename__ = "competition_mock_assignments"
    id = Column(String, primary_key=True, default=uuid_str)
    mock_exam_id = Column(String, ForeignKey("competition_mock_exams.id"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    teacher_id = Column(String, ForeignKey("teachers.id"), nullable=True, index=True)
    assigned_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    status = Column(String(30), default="ASSIGNED", nullable=False)
    current_attempt_number = Column(Integer, default=0, nullable=False)
    max_attempts = Column(Integer, default=1, nullable=False)
    assigned_at = Column(DateTime(timezone=True), server_default=func.now())
    due_at = Column(DateTime(timezone=True), nullable=True)
    instructions = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    mock_exam = relationship("CompetitionMockExam")
    student = relationship("Student")
    teacher = relationship("Teacher")
    assigned_by = relationship("User")

    __table_args__ = (UniqueConstraint("mock_exam_id", "student_id", name="uq_competition_mock_assignment_student"),)


class CompetitionMockAttempt(Base):
    __tablename__ = "competition_mock_attempts"
    id = Column(String, primary_key=True, default=uuid_str)
    mock_assignment_id = Column(String, ForeignKey("competition_mock_assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    mock_exam_id = Column(String, ForeignKey("competition_mock_exams.id"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    attempt_number = Column(Integer, nullable=False)
    status = Column(String(30), default="IN_PROGRESS", nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    duration_seconds = Column(Integer, nullable=False)
    total_questions = Column(Integer, default=0, nullable=False)
    attempted_count = Column(Integer, default=0, nullable=False)
    correct_count = Column(Integer, default=0, nullable=False)
    wrong_count = Column(Integer, default=0, nullable=False)
    unanswered_count = Column(Integer, default=0, nullable=False)
    total_score = Column(Float, default=0, nullable=False)
    max_score = Column(Float, default=0, nullable=False)
    percentage = Column(Float, default=0, nullable=False)
    performance_band = Column(String(50), nullable=True)
    time_taken_seconds = Column(Integer, nullable=True)
    time_utilization_percentage = Column(Float, nullable=True)
    # Set exactly once, the moment notifications/XP+coins/badge evaluation
    # have run for this attempt. Guards against ever double-processing or
    # ever silently skipping those side-effects -- see the matching Alembic
    # migration for the full history of why this exists.
    gamification_processed_at = Column(DateTime(timezone=True), nullable=True)

    mock_assignment = relationship("CompetitionMockAssignment")
    mock_exam = relationship("CompetitionMockExam")
    student = relationship("Student")

    __table_args__ = (UniqueConstraint("mock_assignment_id", "attempt_number", name="uq_competition_mock_attempt_number"),)


class CompetitionMockAttemptAnswer(Base):
    __tablename__ = "competition_mock_attempt_answers"
    id = Column(String, primary_key=True, default=uuid_str)
    mock_attempt_id = Column(String, ForeignKey("competition_mock_attempts.id", ondelete="CASCADE"), nullable=False, index=True)
    mock_question_id = Column(String, ForeignKey("competition_mock_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    selected_option_id = Column(String, ForeignKey("competition_mock_question_options.id"), nullable=True, index=True)
    selected_value = Column(Text, nullable=True)
    is_correct = Column(Boolean, nullable=True)
    marks_awarded = Column(Float, default=0, nullable=False)
    answered_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    mock_attempt = relationship("CompetitionMockAttempt")
    mock_question = relationship("CompetitionMockQuestion")
    selected_option = relationship("CompetitionMockQuestionOption")

    __table_args__ = (UniqueConstraint("mock_attempt_id", "mock_question_id", name="uq_competition_mock_attempt_question_answer"),)


class CompetitionMockResultSummary(Base):
    __tablename__ = "competition_mock_result_summaries"
    id = Column(String, primary_key=True, default=uuid_str)
    mock_attempt_id = Column(String, ForeignKey("competition_mock_attempts.id", ondelete="CASCADE"), unique=True, nullable=False)
    mock_assignment_id = Column(String, ForeignKey("competition_mock_assignments.id"), nullable=False, index=True)
    mock_exam_id = Column(String, ForeignKey("competition_mock_exams.id"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    score = Column(Float, default=0, nullable=False)
    max_score = Column(Float, default=100, nullable=False)
    percentage = Column(Float, default=0, nullable=False)
    accuracy_percentage = Column(Float, default=0, nullable=False)
    time_taken_seconds = Column(Integer, nullable=True)
    time_utilization_percentage = Column(Float, nullable=True)
    performance_band = Column(String(50), nullable=False)
    concept_strengths_json = Column(Text, nullable=True)
    concept_weaknesses_json = Column(Text, nullable=True)
    concept_performance_json = Column(Text, nullable=True)
    recommendation_json = Column(Text, nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    mock_attempt = relationship("CompetitionMockAttempt")
    mock_assignment = relationship("CompetitionMockAssignment")
    mock_exam = relationship("CompetitionMockExam")
    student = relationship("Student")


# ---------------------------------------------------------------------------
# Annual Competition (2026-09) -- the real, single scheduled competition
# event (11 Oct 2026), distinct from the always-available Competition Mock
# practice models above. Deliberately separate/parallel tables, not built on
# top of CompetitionMock*: see docs/project-memory/annual-competition/
# REQUIREMENTS.md and .mathpath/epics/annual-competition-plan.md for the
# full requirements and .mathpath/packages/pkg-01-data-model.md for why.
#
# competition_level_code on these tables must match the internal registry
# keys used by the *_COMPETITION_LEVEL_REGISTRY dicts (e.g. "PM-L1",
# "IM-L4", "MM-L1", "BM-L1", "YLM-L1") -- NOT the client questionnaire's own
# "PL-1"/"Level N" labels, which do not literally match. Any admin-facing
# label translation between the two happens in the service/UI layer, never
# by storing the client's label as the code.
# ---------------------------------------------------------------------------

class CompetitionEvent(Base):
    __tablename__ = "competition_events"
    id = Column(String, primary_key=True, default=uuid_str)
    name = Column(String(255), nullable=False)
    # Status lifecycle (string, not a DB enum -- matches every other status
    # column in this file): DRAFT -> SCHEDULED -> LIVE -> COMPLETED. Results
    # visibility is governed separately by results_release_at / the
    # per-result is_released flag on CompetitionEventResult, not by status.
    status = Column(String(30), default="DRAFT", nullable=False)
    competition_date = Column(DateTime(timezone=True), nullable=False)
    # Nullable: null means "not yet decided" -- the formal Results & Prize
    # Distribution date (1 Nov 2026 per the client doc) is expected here,
    # but this is admin-editable data specifically so a real date change
    # never requires a code change.
    results_release_at = Column(DateTime(timezone=True), nullable=True)
    # Package 10 (go-live rollback plan) emergency stop: a nullable
    # timestamp, matching this schema's own "presence = truthy" convention
    # (results_release_at above, locked_at on CompetitionEventLevelPaper).
    # Deliberately NOT reusing `status` for this -- DRAFT/SCHEDULED/LIVE/
    # COMPLETED already carries its own meaning (mainly: whether the event
    # shows up in a student's discovery list) and overloading it to also
    # mean "emergency stop" would make an admin's normal pre-event DRAFT
    # setup indistinguishable from a mid-event incident. Checked by
    # StartCompetitionEventAttempt (blocks both a brand new attempt AND
    # resuming an existing one -- see that function's own docstring) and by
    # GetCompetitionEventInstructions, so the whole student-facing attempt
    # flow -- not just the discovery list -- is what actually goes dark.
    attempts_suspended_at = Column(DateTime(timezone=True), nullable=True)
    suspension_reason = Column(Text, nullable=True)
    suspended_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    created_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    created_by = relationship("User", foreign_keys=[created_by_user_id])
    suspended_by = relationship("User", foreign_keys=[suspended_by_user_id])


class CompetitionEventSlot(Base):
    __tablename__ = "competition_event_slots"
    id = Column(String, primary_key=True, default=uuid_str)
    event_id = Column(String, ForeignKey("competition_events.id", ondelete="CASCADE"), nullable=False, index=True)
    # OFFLINE / ONLINE_INDIA / ONLINE_INTL per the client doc's three modes.
    mode = Column(String(30), nullable=False)
    slot_label = Column(String(150), nullable=True)
    scheduled_start_at = Column(DateTime(timezone=True), nullable=False)
    scheduled_end_at = Column(DateTime(timezone=True), nullable=False)
    # JSON array of competition_level_code strings this slot serves (e.g.
    # ["YLM-L1", "PM-L1", "PM-L2", "PM-L3"]). Admin-editable on purpose: the
    # client doc's own known conflict (2:00-2:30 PM slot too short for IM-L4/
    # MM-L2's own section timers) gets fixed here as a data edit, never a
    # deploy -- see REQUIREMENTS.md outstanding item 7.
    applicable_level_codes_json = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    event = relationship("CompetitionEvent")


class CompetitionEventLevelPaper(Base):
    __tablename__ = "competition_event_level_papers"
    id = Column(String, primary_key=True, default=uuid_str)
    # 2026-09-12 (Shailesh, Competition Practice feature -- full event
    # decoupling): nullable, not just optional-by-convention -- a PRACTICE
    # row now genuinely has no event at all ("the practice papers should not
    # be related to any event whatsoever, its only for practice leading to
    # the main event"). Always non-null for paper_kind == "OFFICIAL" (still
    # enforced at the service layer, same as every other OFFICIAL/PRACTICE
    # split in this table -- see paper_kind below).
    event_id = Column(String, ForeignKey("competition_events.id", ondelete="CASCADE"), nullable=True, index=True)
    competition_level_code = Column(String(50), nullable=False)
    # FK into the existing, already-shipped Competition Mock paper-generation
    # engine (GenerateCompetitionMockDraft) -- the frozen, ordered question
    # set an admin generates once becomes this level's official paper.
    # Nullable until an admin has generated/linked one.
    mock_exam_id = Column(String, ForeignKey("competition_mock_exams.id"), nullable=True, index=True)
    # PENDING (no paper linked yet) -> READY (paper linked, timers set) ->
    # LOCKED (see the immutability guard below -- set once any real
    # attempt/result exists, or once the parent event's results_release_at
    # is set, whichever comes first).
    status = Column(String(30), default="PENDING", nullable=False)
    locked_at = Column(DateTime(timezone=True), nullable=True)
    # 2026-09-11 (Shailesh, Competition Practice feature): OFFICIAL (the one
    # paper per event+level, as before) or PRACTICE (one of many freshly
    # generated bank papers an admin batch-assigns to a specific student --
    # see assigned_student_id below). The DB-level one-row-per-event+level
    # UniqueConstraint that used to live here has been dropped (a practice
    # bank needs many PRACTICE rows per event+level); it is replaced by an
    # equivalent service-layer guard scoped to paper_kind == "OFFICIAL"
    # inside _GetOrCreateLevelPaper (annual_competition_studio_service.py),
    # so official's exact one-paper-per-level guarantee is unchanged.
    paper_kind = Column(String(20), default="OFFICIAL", nullable=False, server_default="OFFICIAL")
    # The remaining columns are only ever populated for paper_kind ==
    # "PRACTICE" rows -- null for every OFFICIAL row. assigned_student_id is
    # who this specific bank paper belongs to (practice papers are never
    # shared across students, unlike the one shared OFFICIAL paper per
    # level); consumed_at is set once the student submits the practice
    # attempt built on this paper, at which point it is permanently done --
    # no retakes, the student's next practice attempt draws a different,
    # still-unconsumed bank paper.
    assigned_student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=True, index=True)
    assigned_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    assigned_at = Column(DateTime(timezone=True), nullable=True)
    consumed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    event = relationship("CompetitionEvent")
    mock_exam = relationship("CompetitionMockExam")
    assigned_student = relationship("Student", foreign_keys=[assigned_student_id])
    assigned_by = relationship("User", foreign_keys=[assigned_by_user_id])


class CompetitionEventSectionTimer(Base):
    __tablename__ = "competition_event_section_timers"
    id = Column(String, primary_key=True, default=uuid_str)
    level_paper_id = Column(String, ForeignKey("competition_event_level_papers.id", ondelete="CASCADE"), nullable=False, index=True)
    section_number = Column(Integer, nullable=False)
    section_title = Column(String(255), nullable=True)
    # ABACUS / VISUAL / MIXED -- shown on the pre-section instructions
    # screen per the client doc's own requirement.
    mode = Column(String(30), nullable=True)
    time_limit_seconds = Column(Integer, nullable=False)
    display_order = Column(Integer, default=0, nullable=False)

    level_paper = relationship("CompetitionEventLevelPaper")

    __table_args__ = (UniqueConstraint("level_paper_id", "section_number", name="uq_competition_event_section_timer"),)


class CompetitionEventRoster(Base):
    """2026-09-29 (Shailesh, "the real student accounts are also getting
    [assigned a slot] when i have never assigned that ... officially"): the
    explicit, admin-maintained list of students actually eligible for a
    given event. Before this, "Run Assignment Engine (All Students)" with
    no explicit selection would assign every active student on the entire
    platform (see _RosterForEvent's old behavior), which is exactly how a
    slot meant only for test students leaked onto real ones. Now this table
    is the single gate for every assignment path -- the engine's own "All"
    run, its "Selected" run, and the manual/bulk override -- so a student
    who isn't on an event's roster can never be assigned into that event by
    any route. Removing a student from the roster only stops *future*
    assignment/override runs from touching them; it never touches (or
    cascades to) any assignment/attempt/result they already have -- a
    deliberate choice so removing someone mid-event can't quietly erase
    what already happened.
    """
    __tablename__ = "competition_event_rosters"
    id = Column(String, primary_key=True, default=uuid_str)
    event_id = Column(String, ForeignKey("competition_events.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    added_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    added_at = Column(DateTime(timezone=True), server_default=func.now())

    event = relationship("CompetitionEvent")
    student = relationship("Student")
    added_by = relationship("User")

    __table_args__ = (UniqueConstraint("event_id", "student_id", name="uq_competition_event_roster_student"),)


class CompetitionEventAssignment(Base):
    __tablename__ = "competition_event_assignments"
    id = Column(String, primary_key=True, default=uuid_str)
    event_id = Column(String, ForeignKey("competition_events.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_level_code = Column(String(50), nullable=False)
    slot_id = Column(String, ForeignKey("competition_event_slots.id"), nullable=True, index=True)
    # AUTO (produced by the mapping-table assignment engine) or
    # ADMIN_OVERRIDE (a human changed it afterwards). Never silently
    # overwritten by a later AUTO run once ADMIN_OVERRIDE is set.
    assignment_source = Column(String(30), default="AUTO", nullable=False)
    overridden_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    computed_at = Column(DateTime(timezone=True), server_default=func.now())
    is_active = Column(Boolean, default=True, nullable=False)
    # 2026-10-07 (Shailesh, official-paper notifications): the level this
    # student was last NOTIFIED about for this event. NULL = never told.
    # Makes "notify once, and again only if the level changes" a property of
    # the row itself, so every write path can call the notifier freely. See
    # annual_competition_official_notification_service.py.
    notified_level_code = Column(String(50), nullable=True)
    notified_at = Column(DateTime(timezone=True), nullable=True)
    # 2026-10-08 (Shailesh, a slot per student): True when an admin chose
    # this student's slot by hand. NULL/False = worked out from the level.
    # See annual_competition_slot_links.py for the rules.
    slot_chosen_by_admin = Column(Boolean, nullable=True)
    # The slot the student was last told about, so a slot set or changed
    # later is notified once (same idea as notified_level_code).
    notified_slot_id = Column(String, nullable=True)

    event = relationship("CompetitionEvent")
    student = relationship("Student")
    slot = relationship("CompetitionEventSlot")
    overridden_by = relationship("User")

    __table_args__ = (UniqueConstraint("event_id", "student_id", name="uq_competition_event_assignment_student"),)


class CompetitionEventAttempt(Base):
    __tablename__ = "competition_event_attempts"
    id = Column(String, primary_key=True, default=uuid_str)
    # 2026-09-12 (Shailesh, Competition Practice feature -- full event
    # decoupling): nullable for the same reason as CompetitionEventLevelPaper
    # .event_id above -- a PRACTICE attempt has no event at all now. Always
    # non-null for attempt_type == "OFFICIAL".
    event_id = Column(String, ForeignKey("competition_events.id", ondelete="CASCADE"), nullable=True, index=True)
    # 2026-09-11 (Shailesh, Competition Practice feature): nullable because a
    # PRACTICE attempt (see attempt_type below) has no CompetitionEventAssignment
    # at all -- practice access is granted via a bank of
    # CompetitionEventLevelPaper rows (paper_kind == "PRACTICE"), not the
    # permanent per-student-per-event OFFICIAL enrollment this FK was built
    # for. Always non-null for attempt_type == "OFFICIAL".
    assignment_id = Column(String, ForeignKey("competition_event_assignments.id", ondelete="CASCADE"), nullable=True, index=True)
    level_paper_id = Column(String, ForeignKey("competition_event_level_papers.id"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    attempt_number = Column(Integer, default=1, nullable=False)
    # OFFICIAL (the one scored, certificate-eligible attempt against the
    # student's permanent event assignment, as before) or PRACTICE (an
    # unlimited, ungated attempt against one bank paper -- see
    # CompetitionEventLevelPaper.paper_kind). server_default backfills every
    # existing row as OFFICIAL with zero behavior change.
    attempt_type = Column(String(20), default="OFFICIAL", nullable=False, server_default="OFFICIAL")
    # NOT_STARTED -> IN_PROGRESS -> SUBMITTED -> FINALIZED. FINALIZED is set
    # once CompetitionEventResult has been computed for this attempt (either
    # at natural submission or by the reconciliation sweep -- see
    # pkg-04-section-timer-engine.md).
    status = Column(String(30), default="NOT_STARTED", nullable=False)
    # Single-active-session guard: attempt-start issues a fresh token; any
    # heartbeat/answer/submit call carrying a stale token is rejected. Closes
    # the multi-device desync gap identified during plan review.
    session_token = Column(String(100), nullable=True)
    # 2026-10-07 (section screens): True when the paper page that last
    # started/resumed this attempt said it can show the screen before each
    # section. Only then is a newly activated section held back
    # (briefing_pending below). NULL/False = sections follow one another
    # immediately, the behaviour before this feature and what an older
    # cached paper page still expects.
    section_briefing_enabled = Column(Boolean, nullable=True)
    current_section_number = Column(Integer, default=1, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    event = relationship("CompetitionEvent")
    assignment = relationship("CompetitionEventAssignment")
    level_paper = relationship("CompetitionEventLevelPaper")
    student = relationship("Student")

    __table_args__ = (UniqueConstraint("assignment_id", "attempt_number", name="uq_competition_event_attempt_number"),)


class CompetitionEventAttemptSectionState(Base):
    __tablename__ = "competition_event_attempt_section_states"
    id = Column(String, primary_key=True, default=uuid_str)
    attempt_id = Column(String, ForeignKey("competition_event_attempts.id", ondelete="CASCADE"), nullable=False, index=True)
    section_number = Column(Integer, nullable=False)
    # PENDING -> ACTIVE -> COMPLETED (or AUTO_SUBMITTED, when time_limit hit
    # zero without a student submit). There is no PAUSED status: pause is
    # implicit (absence of heartbeats past the grace window), not a stored
    # state, by design -- see pkg-04-section-timer-engine.md.
    status = Column(String(30), default="PENDING", nullable=False)
    # Snapshot of CompetitionEventSectionTimer.time_limit_seconds at the
    # moment this section started, frozen deliberately so a later admin edit
    # to the level paper's timers never retroactively changes a section
    # already in progress or completed.
    time_limit_seconds = Column(Integer, nullable=False)
    # The heartbeat mechanic's persisted state. Written on EVERY heartbeat
    # (never batched) so a server restart mid-competition never loses more
    # than one heartbeat interval of progress.
    remaining_seconds_at_last_heartbeat = Column(Integer, nullable=True)
    last_heartbeat_at = Column(DateTime(timezone=True), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    # 2026-10-07 (section screens): True while this ACTIVE section is still
    # showing its "coming up" screen and the student has not started it.
    # While True: heartbeats deduct no time, the section's questions are not
    # sent, and answers cannot be saved. Cleared by
    # BeginCompetitionEventSection. NULL/False on every row written before
    # this feature and on every section of an attempt whose page did not ask
    # for the screen -- those behave exactly as before.
    briefing_pending = Column(Boolean, nullable=True)

    attempt = relationship("CompetitionEventAttempt")

    __table_args__ = (UniqueConstraint("attempt_id", "section_number", name="uq_competition_event_attempt_section"),)


class CompetitionEventResult(Base):
    __tablename__ = "competition_event_results"
    id = Column(String, primary_key=True, default=uuid_str)
    attempt_id = Column(String, ForeignKey("competition_event_attempts.id", ondelete="CASCADE"), unique=True, nullable=False)
    # 2026-09-12 (Shailesh, Competition Practice feature -- full event
    # decoupling): nullable for the same reason as CompetitionEventAttempt
    # .event_id above -- mirrors AttemptRecord.event_id (see
    # ComputeAndFinalizeCompetitionEventResult), which is now None for every
    # PRACTICE attempt. Always non-null for attempt_type == "OFFICIAL".
    event_id = Column(String, ForeignKey("competition_events.id"), nullable=True, index=True)
    # 2026-09-11 (Shailesh, Competition Practice feature): nullable for the
    # same reason as CompetitionEventAttempt.assignment_id above -- a
    # PRACTICE result's attempt has no assignment to denormalize here.
    # Always non-null for attempt_type == "OFFICIAL".
    assignment_id = Column(String, ForeignKey("competition_event_assignments.id"), nullable=True, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    # Mirrors CompetitionEventAttempt.attempt_type (denormalized here for the
    # same reason the rest of this row denormalizes attempt fields -- so
    # every official-flow-protection filter, e.g. ranking/release/admin and
    # teacher results lists, can filter on the result row directly without a
    # join back to the attempt). server_default backfills every existing row
    # as OFFICIAL with zero behavior change.
    attempt_type = Column(String(20), default="OFFICIAL", nullable=False, server_default="OFFICIAL")
    competition_level_code = Column(String(50), nullable=False)
    score = Column(Float, default=0, nullable=False)
    max_score = Column(Float, default=0, nullable=False)
    percentage = Column(Float, default=0, nullable=False)
    accuracy_percentage = Column(Float, default=0, nullable=False)
    correct_count = Column(Integer, default=0, nullable=False)
    wrong_count = Column(Integer, default=0, nullable=False)
    unanswered_count = Column(Integer, default=0, nullable=False)
    time_taken_seconds = Column(Integer, nullable=True)
    # Per-section time breakdown, captured unconditionally at computation
    # time regardless of which final tie-break formula is later confirmed
    # (REQUIREMENTS.md outstanding item 4) -- so the tie-break rule can be
    # applied or changed without ever needing to re-derive this from raw
    # attempt data.
    per_section_time_json = Column(Text, nullable=True)
    # Per-section score breakdown (totalQuestions/attemptedCount/correctCount/
    # wrongCount/unansweredCount/score/maxScore per section_number), sibling
    # of per_section_time_json above and captured the same way -- unconditionally
    # at computation time, for both OFFICIAL and PRACTICE attempts. Added for
    # the Annual Competition Practice Reports feature (2026-09-16, Shailesh
    # package 1): the per-student and per-level analytics need a score/
    # accuracy/attempted view per section, not just the whole-paper totals
    # above. Nullable/additive -- a result finalized before this column
    # existed simply has NULL here until RecomputeAnnualCompetitionPractice-
    # Results/RecomputeAnnualCompetitionResults (both already idempotent,
    # already safe to re-run) backfills it, exactly like every other
    # recompute-driven formula fix in this file.
    per_section_score_json = Column(Text, nullable=True)
    rank = Column(Integer, nullable=True)
    # Maximally private by default: only the student's own result is ever
    # visible until is_released flips (REQUIREMENTS.md outstanding item 5).
    # Admin can always see it regardless of is_released.
    is_released = Column(Boolean, default=False, nullable=False)
    released_at = Column(DateTime(timezone=True), nullable=True)
    released_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    # Package 10 (go-live rollback plan): lets an admin exclude one specific
    # result -- wrong paper linked, a data entry mistake, a confirmed
    # integrity issue -- from ranking, student/parent visibility, and
    # certificates, WITHOUT touching anything else for that event (no other
    # student's rank, release state, or certificate is affected). Deliberately
    # separate from is_released: a voided result must never become visible
    # just because it was previously released, or become visible later if
    # released again -- see VoidCompetitionEventResult's own docstring in
    # annual_competition_scoring_service.py for why voiding and (un)release
    # are independent axes, same reasoning as is_released vs rank already
    # documented on this class.
    is_voided = Column(Boolean, default=False, nullable=False)
    voided_reason = Column(Text, nullable=True)
    voided_at = Column(DateTime(timezone=True), nullable=True)
    voided_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    computed_at = Column(DateTime(timezone=True), server_default=func.now())

    attempt = relationship("CompetitionEventAttempt")
    event = relationship("CompetitionEvent")
    assignment = relationship("CompetitionEventAssignment")
    student = relationship("Student")
    released_by = relationship("User", foreign_keys=[released_by_user_id])
    voided_by = relationship("User", foreign_keys=[voided_by_user_id])


class CompetitionEventAttemptAnswer(Base):
    __tablename__ = "competition_event_attempt_answers"
    # Package 5 (student live-attempt UI). Deliberately not part of Package
    # 1's original data model -- Package 4 (section-timer engine) needed no
    # answer data at all, and adding this table now, alongside the screen
    # that's the only thing that ever writes to it, keeps the two concerns
    # from being entangled. Mirrors CompetitionMockAttemptAnswer's shape
    # exactly (same mock_question_id/option FKs -- an Annual Competition
    # attempt answers the SAME frozen CompetitionMockQuestion rows its
    # linked CompetitionEventLevelPaper.mock_exam_id points at) rather than
    # inventing a parallel question/option model. Client tie-break item 4
    # ("who made a mistake first, later wins") is derivable from this table
    # alone: order by the joined question's question_number (identical
    # order for every student on the same level paper -- see the "Paper
    # fairness" note in REQUIREMENTS.md) and find the first is_correct=False
    # row, so no separate ordering/sequence column is needed here.
    id = Column(String, primary_key=True, default=uuid_str)
    attempt_id = Column(String, ForeignKey("competition_event_attempts.id", ondelete="CASCADE"), nullable=False, index=True)
    mock_question_id = Column(String, ForeignKey("competition_mock_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    selected_option_id = Column(String, ForeignKey("competition_mock_question_options.id"), nullable=True, index=True)
    # Point 8 (Shailesh, 2026-09-08): the Annual Competition attempt screen
    # now matches DPS's typed-answer-box layout instead of MCQ picks, so
    # grading compares this typed value against CompetitionMockQuestion.
    # correct_answer via the same answers_match() DPS already uses --
    # selected_option_id above is deliberately left in place (nullable,
    # never written by the new save path) rather than dropped, since the
    # underlying question bank still generates MCQ options for Competition
    # Mock Practice's own (unchanged) MCQ flow. Named selected_value to
    # match competition_mock_attempt_answers.selected_value's existing
    # naming convention, not a new one.
    selected_value = Column(Text, nullable=True)
    is_correct = Column(Boolean, nullable=True)
    answered_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    attempt = relationship("CompetitionEventAttempt")
    mock_question = relationship("CompetitionMockQuestion")
    selected_option = relationship("CompetitionMockQuestionOption")

    __table_args__ = (UniqueConstraint("attempt_id", "mock_question_id", name="uq_competition_event_attempt_question_answer"),)


class CompetitionEventAttemptRetryGrant(Base):
    __tablename__ = "competition_event_attempt_retry_grants"
    # REQUIREMENTS.md outstanding item 6 ("only once unless there is a
    # technical issue from our end"). Package 4 already enforces the
    # single-attempt part unconditionally (StartCompetitionEventAttempt
    # rejects any second start once the existing attempt reaches a terminal
    # status); this table is the admin-only escape hatch for a genuine
    # technical-issue retake, and nothing else. Deliberately mirrors
    # AssignmentReattemptPermission's own shape and lifecycle (APPROVED ->
    # USED, checked at start time, consumed the moment the resulting fresh
    # attempt is created) rather than the more complex
    # BuildManualRetryAssignment/allow_assignment_reattempt_route DPS
    # precedent, which creates a whole new Assignment object -- that doesn't
    # map here, since a CompetitionEventAssignment is a permanent event
    # enrollment, not a per-attempt object. A granted retry instead produces
    # a new CompetitionEventAttempt row with the next attempt_number on the
    # SAME assignment, which CompetitionEventAttempt already supports via
    # its (assignment_id, attempt_number) unique constraint.
    id = Column(String, primary_key=True, default=uuid_str)
    event_id = Column(String, ForeignKey("competition_events.id", ondelete="CASCADE"), nullable=False, index=True)
    assignment_id = Column(String, ForeignKey("competition_event_assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    granted_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    # Required (NOT NULL, unlike AssignmentReattemptPermission.reason which
    # is nullable) -- a retry override against a real, scored competition
    # attempt should never be grantable without a stated reason on record.
    reason = Column(Text, nullable=False)
    # APPROVED -> USED. No REJECTED/REVOKED state: an admin who changes their
    # mind simply never triggers the resulting attempt start; there is no
    # student-visible "pending request" state to reject in the first place,
    # since only an admin can create this row at all.
    status = Column(String(30), default="APPROVED", nullable=False)
    used_attempt_id = Column(String, ForeignKey("competition_event_attempts.id"), nullable=True, index=True)
    granted_at = Column(DateTime(timezone=True), server_default=func.now())
    used_at = Column(DateTime(timezone=True), nullable=True)

    event = relationship("CompetitionEvent")
    assignment = relationship("CompetitionEventAssignment")
    student = relationship("Student")
    granted_by = relationship("User", foreign_keys=[granted_by_user_id])
    used_attempt = relationship("CompetitionEventAttempt", foreign_keys=[used_attempt_id])


class AssessmentBlueprint(Base):
    __tablename__ = "assessment_blueprints"
    id = Column(String, primary_key=True, default=uuid_str)
    title = Column(String(255), nullable=False)
    module_id = Column(String, ForeignKey("modules.id", ondelete="CASCADE"), nullable=False, index=True)
    level_id = Column(String, ForeignKey("levels.id", ondelete="CASCADE"), nullable=False, index=True)
    total_questions = Column(Integer, nullable=False)
    total_marks = Column(Float, default=100, nullable=False)
    marks_per_question = Column(Float, nullable=False)
    duration_seconds = Column(Integer, nullable=False)
    passing_percentage = Column(Float, default=70, nullable=False)
    instructions = Column(Text, nullable=True)
    status = Column(String(30), default="DRAFT", nullable=False)
    created_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    module = relationship("Module")
    level = relationship("Level")
    created_by = relationship("User")


class AssessmentBlueprintLesson(Base):
    __tablename__ = "assessment_blueprint_lessons"
    id = Column(String, primary_key=True, default=uuid_str)
    blueprint_id = Column(String, ForeignKey("assessment_blueprints.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_id = Column(String, ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    question_count = Column(Integer, nullable=False)
    display_order = Column(Integer, default=0, nullable=False)
    concept_rule_json = Column(Text, nullable=True)

    blueprint = relationship("AssessmentBlueprint")
    lesson = relationship("Lesson")

    __table_args__ = (UniqueConstraint("blueprint_id", "lesson_id", name="uq_assessment_blueprint_lesson"),)


class AssessmentBlueprintSection(Base):
    """Section-wise question distribution for a blueprint (2026-07-22,
    Shailesh: assessments should mirror the exact sections that level's
    competition mock exam uses, not a lesson-wise split). Coexists with
    AssessmentBlueprintLesson rather than replacing it -- IM and MM
    blueprints use this table (their levels have a curated section registry
    in competition_mock_generation_service.py); YLM (and any module without
    one yet) keeps using AssessmentBlueprintLesson unchanged. A blueprint
    only ever has rows in one of the two tables, decided by
    SECTION_WISE_ASSESSMENT_MODULES in assessment_blueprint_service.py.

    section_key is intentionally the only section identifier stored here --
    the same convention AssessmentBlueprintLesson uses for lesson_id: title,
    display number, and concept pool are always resolved live from that
    level's registry entry (via section_key), never snapshotted, so a
    blueprint can never silently drift from the mock section it's supposed
    to mirror.
    """
    __tablename__ = "assessment_blueprint_sections"
    id = Column(String, primary_key=True, default=uuid_str)
    blueprint_id = Column(String, ForeignKey("assessment_blueprints.id", ondelete="CASCADE"), nullable=False, index=True)
    section_key = Column(String(100), nullable=False)
    # 0 = the section is left out of this paper (2026-11-02, Shailesh: "it
    # must have all the sections but still lets have the option of omission
    # in special scenarios"). At least one section always has questions.
    question_count = Column(Integer, nullable=False)
    display_order = Column(Integer, default=0, nullable=False)
    # Whole-number marks for each question in this section, set by the admin
    # (2026-11-02). Null = a structure saved before this existed: the old
    # rule applies (1, or 5 for Skill Stacker / Concept Drill).
    marks_per_question = Column(Integer, nullable=True)

    blueprint = relationship("AssessmentBlueprint")

    __table_args__ = (UniqueConstraint("blueprint_id", "section_key", name="uq_assessment_blueprint_section"),)


class AssessmentVersion(Base):
    __tablename__ = "assessment_versions"
    id = Column(String, primary_key=True, default=uuid_str)
    blueprint_id = Column(String, ForeignKey("assessment_blueprints.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    status = Column(String(30), default="DRAFT", nullable=False)
    generation_mode = Column(String(50), default="BLUEPRINT_LOCKED", nullable=False)
    seed = Column(Text, nullable=True)
    total_questions = Column(Integer, nullable=False)
    total_marks = Column(Float, default=100, nullable=False)
    marks_per_question = Column(Float, nullable=False)
    duration_seconds = Column(Integer, nullable=False)
    generated_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    published_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    generated_at = Column(DateTime(timezone=True), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    blueprint = relationship("AssessmentBlueprint")
    generated_by = relationship("User", foreign_keys=[generated_by_user_id])
    published_by = relationship("User", foreign_keys=[published_by_user_id])

    __table_args__ = (UniqueConstraint("blueprint_id", "version_number", name="uq_assessment_version_number"),)


class AssessmentQuestion(Base):
    __tablename__ = "assessment_questions"
    id = Column(String, primary_key=True, default=uuid_str)
    assessment_version_id = Column(String, ForeignKey("assessment_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    # Nullable as of 2026-07-22 (section-wise assessments): a question
    # generated from a mock-style section's concept pool (see
    # AssessmentBlueprintSection) has no single owning Lesson -- a section
    # like "MM_MULTIPLICATION" spans several lessons' worth of concepts.
    # Legacy lesson-wise questions (YLM, and any pre-existing IM/MM rows)
    # keep a real lesson_id; QuestionPayload() and every other reader
    # already null-guards this field.
    lesson_id = Column(String, ForeignKey("lessons.id"), nullable=True, index=True)
    question_number = Column(Integer, nullable=False)
    lesson_question_number = Column(Integer, nullable=False)
    display_type = Column(String(50), default="VERTICAL", nullable=False)
    question_text = Column(Text, nullable=True)
    operands_json = Column(Text, nullable=True)
    operators_json = Column(Text, nullable=True)
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text, nullable=True)
    difficulty = Column(String(50), nullable=True)
    concept_tag = Column(String(100), nullable=True)
    # The marks this question is worth, fixed when the paper is generated
    # (2026-11-02). Null = a paper generated before this existed: marks then
    # come from the old concept rule (ResolvedAssessmentQuestionMark).
    marks = Column(Float, nullable=True)
    source_type = Column(String(50), default="ASSESSMENT_ENGINE", nullable=False)
    source_reference_id = Column(String, nullable=True)
    seed = Column(Text, nullable=False)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    assessment_version = relationship("AssessmentVersion")
    lesson = relationship("Lesson")

    __table_args__ = (UniqueConstraint("assessment_version_id", "question_number", name="uq_assessment_version_question_number"),)


class AssessmentQuestionOption(Base):
    __tablename__ = "assessment_question_options"
    id = Column(String, primary_key=True, default=uuid_str)
    assessment_question_id = Column(String, ForeignKey("assessment_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    option_label = Column(String(1), nullable=False)
    option_value = Column(Text, nullable=False)
    is_correct = Column(Boolean, default=False, nullable=False)
    display_order = Column(Integer, nullable=False)

    assessment_question = relationship("AssessmentQuestion")

    __table_args__ = (UniqueConstraint("assessment_question_id", "option_label", name="uq_assessment_question_option_label"),)


class AssessmentAssignment(Base):
    __tablename__ = "assessment_assignments"
    id = Column(String, primary_key=True, default=uuid_str)
    assessment_version_id = Column(String, ForeignKey("assessment_versions.id"), nullable=False, index=True)
    blueprint_id = Column(String, ForeignKey("assessment_blueprints.id"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    teacher_id = Column(String, ForeignKey("teachers.id"), nullable=True, index=True)
    assigned_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    status = Column(String(30), default="ASSIGNED", nullable=False)
    assessment_assignment_type = Column(String(30), default="ORIGINAL", nullable=False)
    source_assignment_id = Column(String, ForeignKey("assessment_assignments.id"), nullable=True, index=True)
    reattempt_approval_id = Column(String, nullable=True)
    current_attempt_number = Column(Integer, default=0, nullable=False)
    max_attempts = Column(Integer, default=1, nullable=False)
    assigned_at = Column(DateTime(timezone=True), server_default=func.now())
    due_at = Column(DateTime(timezone=True), nullable=True)
    # 2026-11-02 (Shailesh): the date and time the teacher sets for this
    # student. The instructions open 10 minutes before it and Start opens at
    # it. Null = no set time (the test account, and assessments assigned
    # before this rule), which opens straight away as before.
    scheduled_start_at = Column(DateTime(timezone=True), nullable=True)
    instructions = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    # 2026-12-09 (Shailesh): how the student sits it. ONLINE on the portal,
    # or PAPER in class (the printed paper), whose marks the teacher enters.
    sitting_mode = Column(String(20), default="ONLINE", server_default="ONLINE", nullable=False)

    assessment_version = relationship("AssessmentVersion")
    blueprint = relationship("AssessmentBlueprint")
    student = relationship("Student")
    teacher = relationship("Teacher")
    assigned_by = relationship("User")
    source_assignment = relationship("AssessmentAssignment", remote_side=[id], foreign_keys=[source_assignment_id])

    __table_args__ = (UniqueConstraint("assessment_version_id", "student_id", name="uq_assessment_assignment_student_version"),)


class AssessmentAttempt(Base):
    __tablename__ = "assessment_attempts"
    id = Column(String, primary_key=True, default=uuid_str)
    assessment_assignment_id = Column(String, ForeignKey("assessment_assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    assessment_version_id = Column(String, ForeignKey("assessment_versions.id"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    attempt_number = Column(Integer, nullable=False)
    attempt_type = Column(String(30), default="ORIGINAL", nullable=False)
    status = Column(String(30), default="IN_PROGRESS", nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    duration_seconds = Column(Integer, nullable=False)
    total_questions = Column(Integer, default=0, nullable=False)
    attempted_count = Column(Integer, default=0, nullable=False)
    correct_count = Column(Integer, default=0, nullable=False)
    wrong_count = Column(Integer, default=0, nullable=False)
    unanswered_count = Column(Integer, default=0, nullable=False)
    total_score = Column(Float, default=0, nullable=False)
    max_score = Column(Float, default=0, nullable=False)
    percentage = Column(Float, default=0, nullable=False)
    performance_band = Column(String(50), nullable=True)
    result_status = Column(String(50), nullable=True)
    time_taken_seconds = Column(Integer, nullable=True)
    # Set exactly once, the moment this attempt's completion notification has
    # run. Also doubles as the idempotency guard for the lazy-auto-submit
    # safety net (see GetAssessmentAttemptForStudent) so a timer-expiry
    # completion detected via a plain GET can never double-process or race
    # with an explicit submit/auto-submit call.
    notification_processed_at = Column(DateTime(timezone=True), nullable=True)
    # Set exactly once, the moment this attempt's XP/coin award has run.
    # Separate from notification_processed_at above so the two idempotency
    # guards can't interfere with each other -- see EconomyService's
    # evaluate_activity_performance() and the matching Alembic migration.
    gamification_processed_at = Column(DateTime(timezone=True), nullable=True)
    # 2026-11-02 (Shailesh): the upcoming-section slide pauses the paper's
    # timer. {"<section number>": {"shownAt": iso, "creditedSeconds": n}};
    # each section's pause is credited once, capped, by moving expires_at on.
    section_briefings_json = Column(Text, nullable=True)
    # 2026-12-09 (Shailesh): an attempt sat on paper in class. Its marks are
    # entered by section (paper_marks_json: [{sectionNumber, key, title,
    # questionCount, marksEach, maxMarks, marks, correct}]) by the teacher or
    # an admin (recorded_by_user_id); admin corrections, with their reason,
    # are kept in paper_history_json.
    sitting_mode = Column(String(20), default="ONLINE", server_default="ONLINE", nullable=False)
    paper_marks_json = Column(Text, nullable=True)
    recorded_by_user_id = Column(String, ForeignKey("users.id"), nullable=True)
    paper_history_json = Column(Text, nullable=True)

    assessment_assignment = relationship("AssessmentAssignment")
    assessment_version = relationship("AssessmentVersion")
    student = relationship("Student")

    __table_args__ = (UniqueConstraint("assessment_assignment_id", "attempt_number", name="uq_assessment_attempt_number"),)


class AssessmentAttemptAnswer(Base):
    __tablename__ = "assessment_attempt_answers"
    id = Column(String, primary_key=True, default=uuid_str)
    assessment_attempt_id = Column(String, ForeignKey("assessment_attempts.id", ondelete="CASCADE"), nullable=False, index=True)
    assessment_question_id = Column(String, ForeignKey("assessment_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    selected_option_id = Column(String, ForeignKey("assessment_question_options.id"), nullable=True, index=True)
    selected_value = Column(Text, nullable=True)
    is_correct = Column(Boolean, nullable=True)
    marks_awarded = Column(Float, default=0, nullable=False)
    answered_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    assessment_attempt = relationship("AssessmentAttempt")
    assessment_question = relationship("AssessmentQuestion")
    selected_option = relationship("AssessmentQuestionOption")

    __table_args__ = (UniqueConstraint("assessment_attempt_id", "assessment_question_id", name="uq_assessment_attempt_question_answer"),)


class AssessmentResult(Base):
    __tablename__ = "assessment_results"
    id = Column(String, primary_key=True, default=uuid_str)
    assessment_attempt_id = Column(String, ForeignKey("assessment_attempts.id", ondelete="CASCADE"), unique=True, nullable=False)
    assessment_assignment_id = Column(String, ForeignKey("assessment_assignments.id"), nullable=False, index=True)
    assessment_version_id = Column(String, ForeignKey("assessment_versions.id"), nullable=False, index=True)
    blueprint_id = Column(String, ForeignKey("assessment_blueprints.id"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    score = Column(Float, default=0, nullable=False)
    max_score = Column(Float, default=100, nullable=False)
    percentage = Column(Float, default=0, nullable=False)
    performance_band = Column(String(50), nullable=False)
    result_status = Column(String(50), nullable=False)
    cleared = Column(Boolean, default=False, nullable=False)
    level_cleared = Column(Boolean, default=False, nullable=False)
    completion_date = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    assessment_attempt = relationship("AssessmentAttempt")
    assessment_assignment = relationship("AssessmentAssignment")
    assessment_version = relationship("AssessmentVersion")
    blueprint = relationship("AssessmentBlueprint")
    student = relationship("Student")



class AssessmentAttemptRemark(Base):
    __tablename__ = "assessment_attempt_remarks"
    id = Column(String, primary_key=True, default=uuid_str)
    assessment_attempt_id = Column(String, ForeignKey("assessment_attempts.id", ondelete="CASCADE"), nullable=False, index=True)
    remark_text = Column(Text, nullable=False)
    feedback_category = Column(String(80), nullable=False)
    feedback_variant = Column(String(80), nullable=False)
    feedback_tone = Column(String(80), nullable=False)
    score_band = Column(String(80), nullable=True)
    created_by_user_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by_role = Column(String(30), nullable=False)
    updated_by_user_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    deleted_by_user_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    assessment_attempt = relationship("AssessmentAttempt")
    created_by = relationship("User", foreign_keys=[created_by_user_id])
    updated_by = relationship("User", foreign_keys=[updated_by_user_id])
    deleted_by = relationship("User", foreign_keys=[deleted_by_user_id])




class StudentLevelPromotion(Base):
    __tablename__ = "student_level_promotions"
    id = Column(String, primary_key=True, default=uuid_str)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    student_code = Column(String(50), nullable=True)
    from_module_id = Column(String, ForeignKey("modules.id"), nullable=True, index=True)
    from_module_code = Column(String(20), nullable=True)
    from_level_id = Column(String, ForeignKey("levels.id"), nullable=False, index=True)
    from_level_code = Column(String(50), nullable=True)
    to_module_id = Column(String, ForeignKey("modules.id"), nullable=True, index=True)
    to_module_code = Column(String(20), nullable=True)
    to_level_id = Column(String, ForeignKey("levels.id"), nullable=False, index=True)
    to_level_code = Column(String(50), nullable=True)
    assessment_assignment_id = Column(String, ForeignKey("assessment_assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    assessment_attempt_id = Column(String, ForeignKey("assessment_attempts.id", ondelete="SET NULL"), nullable=True, index=True)
    assessment_result_id = Column(String, ForeignKey("assessment_results.id", ondelete="SET NULL"), nullable=True, index=True)
    score = Column(Float, nullable=True)
    max_score = Column(Float, nullable=True)
    percentage = Column(Float, nullable=True)
    status = Column(String(30), default="PROMOTED", nullable=False)
    promoted_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    promoted_at = Column(DateTime(timezone=True), server_default=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    student = relationship("Student")
    from_level = relationship("Level", foreign_keys=[from_level_id])
    to_level = relationship("Level", foreign_keys=[to_level_id])
    assessment_assignment = relationship("AssessmentAssignment")
    assessment_attempt = relationship("AssessmentAttempt")
    assessment_result = relationship("AssessmentResult")
    promoted_by = relationship("User")

    __table_args__ = (
        UniqueConstraint("student_id", "assessment_assignment_id", "from_level_id", name="uq_student_level_promotion_assignment"),
    )


class AssessmentReattemptApproval(Base):
    __tablename__ = "assessment_reattempt_approvals"
    id = Column(String, primary_key=True, default=uuid_str)
    assessment_assignment_id = Column(String, ForeignKey("assessment_assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    assessment_attempt_id = Column(String, ForeignKey("assessment_attempts.id"), nullable=True, index=True)
    requested_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    approved_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    status = Column(String(30), default="PENDING", nullable=False)
    reason = Column(Text, nullable=True)
    admin_note = Column(Text, nullable=True)
    next_attempt_number = Column(Integer, nullable=True)
    requested_at = Column(DateTime(timezone=True), server_default=func.now())
    approved_at = Column(DateTime(timezone=True), nullable=True)
    used_at = Column(DateTime(timezone=True), nullable=True)

    assessment_assignment = relationship("AssessmentAssignment", foreign_keys=[assessment_assignment_id])
    student = relationship("Student")
    assessment_attempt = relationship("AssessmentAttempt")
    requested_by = relationship("User", foreign_keys=[requested_by_user_id])
    approved_by = relationship("User", foreign_keys=[approved_by_user_id])


class Assignment(Base):
    __tablename__ = "assignments"
    id = Column(String, primary_key=True, default=uuid_str)
    assignment_type = Column(String(30), nullable=False)
    dps_id = Column(String, ForeignKey("dps.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    assigned_to_type = Column(String(30), nullable=False)
    assigned_to_id = Column(String, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    instructions = Column(Text)
    start_time = Column(DateTime(timezone=True), nullable=True)
    end_time = Column(DateTime(timezone=True), nullable=True)
    allow_reattempt = Column(Boolean, default=False, nullable=False)
    show_result_immediately = Column(Boolean, default=True, nullable=False)
    show_correct_answers_after_submit = Column(Boolean, default=True, nullable=False)
    attempt_group_id = Column(String, nullable=True, index=True)
    source_assignment_id = Column(String, ForeignKey("assignments.id", ondelete="SET NULL"), nullable=True, index=True)
    retry_attempt_number = Column(Integer, default=0, nullable=False)
    assignment_source = Column(String(30), default="ORIGINAL", nullable=False)
    auto_retry_limit = Column(Integer, default=2, nullable=False)
    requires_manual_intervention = Column(Boolean, default=False, nullable=False)
    manual_intervention_reason = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    # Guards the weekly-scheduled DPS "sheet unlocked" notification so it
    # fires exactly once per assignment, whichever code path notices its
    # start_time has arrived first -- immediate creation-time notify (when
    # start_time is None or already past), or the lazy catch-up check in
    # NotifyMissedPracticeUnlocks() run from the notifications bell and the
    # student assignment list. NULL means "not yet notified".
    notified_at = Column(DateTime(timezone=True), nullable=True)
    dps = relationship("DPS")
    source_assignment = relationship("Assignment", remote_side=[id], foreign_keys=[source_assignment_id])


class AssignmentReattemptPermission(Base):
    __tablename__ = "assignment_reattempt_permissions"
    id = Column(String, primary_key=True, default=uuid_str)
    assignment_id = Column(String, ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    dps_id = Column(String, ForeignKey("dps.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    allowed_by_user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    reason = Column(Text, nullable=True)
    status = Column(String(30), default="APPROVED", nullable=False)
    used_assignment_id = Column(String, ForeignKey("assignments.id"), nullable=True, index=True)
    allowed_at = Column(DateTime(timezone=True), server_default=func.now())
    used_at = Column(DateTime(timezone=True), nullable=True)


class GeneratedQuestionSet(Base):
    __tablename__ = "generated_question_sets"
    id = Column(String, primary_key=True, default=uuid_str)
    assignment_id = Column(String, ForeignKey("assignments.id"), nullable=True, index=True)
    dps_id = Column(String, ForeignKey("dps.id"), nullable=False, index=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    mode = Column(String(30), nullable=False)
    seed = Column(Text, nullable=False)
    generated_at = Column(DateTime(timezone=True), server_default=func.now())

class GeneratedQuestion(Base):
    __tablename__ = "generated_questions"
    id = Column(String, primary_key=True, default=uuid_str)
    question_set_id = Column(String, ForeignKey("generated_question_sets.id", ondelete="CASCADE"), nullable=False, index=True)
    dps_section_id = Column(String, ForeignKey("dps_sections.id"), nullable=True, index=True)
    question_number = Column(Integer, nullable=False)
    display_type = Column(String(50), default="VERTICAL", nullable=False)
    question_text = Column(Text)
    operands_json = Column(Text)
    operators_json = Column(Text)
    correct_answer = Column(Text, nullable=False)
    seed = Column(Text, nullable=False)
    metadata_json = Column(Text)
    __table_args__ = (UniqueConstraint("question_set_id", "question_number", name="uq_set_question_number"),)

class QuestionOption(Base):
    __tablename__ = "question_options"
    id = Column(String, primary_key=True, default=uuid_str)
    question_id = Column(String, ForeignKey("generated_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    option_label = Column(String(1), nullable=False)
    option_value = Column(Text, nullable=False)
    is_correct = Column(Boolean, default=False, nullable=False)
    display_order = Column(Integer, nullable=False)
    __table_args__ = (UniqueConstraint("question_id", "option_label", name="uq_question_option_label"),)

class Attempt(Base):
    __tablename__ = "attempts"
    id = Column(String, primary_key=True, default=uuid_str)
    assignment_id = Column(String, ForeignKey("assignments.id"), nullable=True, index=True)
    dps_id = Column(String, ForeignKey("dps.id", ondelete="CASCADE"), nullable=False, index=True)
    question_set_id = Column(String, ForeignKey("generated_question_sets.id"), unique=True, nullable=True)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    mode = Column(String(30), nullable=False)
    status = Column(String(30), default="IN_PROGRESS", nullable=False)
    attempt_group_id = Column(String, nullable=True, index=True)
    attempt_number = Column(Integer, default=0, nullable=False)
    attempt_source = Column(String(30), default="ORIGINAL", nullable=False)
    requires_manual_intervention = Column(Boolean, default=False, nullable=False)
    cleared_at_attempt = Column(Boolean, default=False, nullable=False)
    benchmark_status = Column(String(30), default="PENDING", nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    duration_seconds = Column(Integer, nullable=False)
    total_questions = Column(Integer, default=0, nullable=False)
    attempted_count = Column(Integer, default=0, nullable=False)
    correct_count = Column(Integer, default=0, nullable=False)
    wrong_count = Column(Integer, default=0, nullable=False)
    unanswered_count = Column(Integer, default=0, nullable=False)
    total_score = Column(Float, default=0, nullable=False)
    max_score = Column(Float, default=0, nullable=False)
    accuracy_percentage = Column(Float, default=0, nullable=False)
    time_taken_seconds = Column(Integer, nullable=True)
    # Set exactly once, the moment this attempt's completion notification (and
    # its retry-assignment notification, if any) has run. Guards against
    # ever double-processing or ever silently skipping it -- see the matching
    # Alembic migration for the full history of why this exists.
    notification_processed_at = Column(DateTime(timezone=True), nullable=True)
    # Set exactly once, the moment this attempt's XP/coin award has run.
    # Separate from notification_processed_at above so the two idempotency
    # guards can't interfere with each other -- see EconomyService's
    # evaluate_activity_performance() and the matching Alembic migration.
    gamification_processed_at = Column(DateTime(timezone=True), nullable=True)
    # ON_TIME / LATE / NOT_SCHEDULED -- set once in submit_attempt(), read by
    # both the punctuality XP/coin bonus (economy_service.py) and the DPS
    # leaderboard's Punctuality % column (leaderboard_service.py). See
    # migration 6357865120b5.
    punctuality_status = Column(String(20), nullable=True, default="NOT_SCHEDULED")

class AttemptAnswer(Base):
    __tablename__ = "attempt_answers"
    id = Column(String, primary_key=True, default=uuid_str)
    attempt_id = Column(String, ForeignKey("attempts.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = Column(String, ForeignKey("generated_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    selected_option_id = Column(String, ForeignKey("question_options.id"), nullable=True, index=True)
    selected_value = Column(Text)
    is_correct = Column(Boolean, nullable=True)
    marks_awarded = Column(Float, default=0, nullable=False)
    answered_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (UniqueConstraint("attempt_id", "question_id", name="uq_attempt_question_answer"),)

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(String, primary_key=True, default=uuid_str)
    user_id = Column(String, ForeignKey("users.id"), nullable=True, index=True)
    student_id = Column(String, ForeignKey("students.id"), nullable=True, index=True)
    attempt_id = Column(String, ForeignKey("attempts.id"), nullable=True, index=True)
    event_type = Column(String(100), nullable=False)
    event_data_json = Column(Text)
    ip_address = Column(String(100))
    user_agent = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class AssessmentReadinessTestingOverride(Base):
    __tablename__ = "assessment_readiness_testing_overrides"
    id = Column(String, primary_key=True, default=uuid_str)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    student_code = Column(String(50), nullable=True)
    module_id = Column(String, ForeignKey("modules.id", ondelete="SET NULL"), nullable=True, index=True)
    module_code = Column(String(50), nullable=True)
    module_name = Column(String(150), nullable=True)
    level_id = Column(String, ForeignKey("levels.id", ondelete="SET NULL"), nullable=False, index=True)
    level_code = Column(String(50), nullable=True)
    level_name = Column(String(150), nullable=True)
    status = Column(String(30), default="ACTIVE", nullable=False)
    reason = Column(Text, nullable=True)
    enabled_by_user_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    enabled_at = Column(DateTime(timezone=True), server_default=func.now())
    disabled_by_user_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    disabled_at = Column(DateTime(timezone=True), nullable=True)
    used_for_assessment_assignment_id = Column(String, ForeignKey("assessment_assignments.id", ondelete="SET NULL"), nullable=True, index=True)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    student = relationship("Student")
    module = relationship("Module")
    level = relationship("Level")
    enabled_by = relationship("User", foreign_keys=[enabled_by_user_id])
    disabled_by = relationship("User", foreign_keys=[disabled_by_user_id])


class Notification(Base):
    __tablename__ = "notifications"
    id = Column(String, primary_key=True, default=uuid_str)

    recipient_user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_role = Column(String(30), nullable=False)
    actor_user_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_role = Column(String(30), nullable=True)

    student_id = Column(String, ForeignKey("students.id", ondelete="SET NULL"), nullable=True, index=True)
    teacher_id = Column(String, ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True, index=True)
    module_id = Column(String, ForeignKey("modules.id", ondelete="SET NULL"), nullable=True, index=True)
    level_id = Column(String, ForeignKey("levels.id", ondelete="SET NULL"), nullable=True, index=True)
    lesson_id = Column(String, ForeignKey("lessons.id", ondelete="SET NULL"), nullable=True, index=True)
    dps_id = Column(String, ForeignKey("dps.id", ondelete="SET NULL"), nullable=True, index=True)

    assessment_id = Column(String, nullable=True)
    attempt_id = Column(String, nullable=True)
    report_delivery_id = Column(String, nullable=True)

    type = Column(String(80), nullable=False)
    category = Column(String(40), nullable=False)
    title = Column(String(180), nullable=False)
    message = Column(Text, nullable=True)

    target_route = Column(String(255), nullable=True)
    target_tab = Column(String(80), nullable=True)
    target_sub_tab = Column(String(80), nullable=True)
    color_variant = Column(String(40), default="INFO", nullable=False)

    is_read = Column(Boolean, default=False, nullable=False)
    read_at = Column(DateTime(timezone=True), nullable=True)
    metadata_json = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    recipient = relationship("User", foreign_keys=[recipient_user_id])
    actor = relationship("User", foreign_keys=[actor_user_id])
    student = relationship("Student")
    teacher = relationship("Teacher")
    module = relationship("Module")
    level = relationship("Level")
    lesson = relationship("Lesson")
    dps = relationship("DPS")


class ParentReportEmailLog(Base):
    """Parent progress report generation/publish log.

    Historically this tracked email delivery (hence the table/class name and
    several legacy columns below). Email sending for parent reports was
    removed in favor of admin-generated, teacher-downloadable PDF reports
    (see docs/project-memory/OPEN_ISSUES.md). The table name and several
    columns are kept as-is to avoid a destructive migration; their meaning
    has shifted as noted:
      - recipient_email / recipient_type: no longer used for email delivery.
        Populated with placeholder values ("" / "GENERATED") for new rows.
      - sent_by_user_id / sent_at: now mean "generated_by" / "generated_at".
      - status: now one of GENERATED / PUBLISHED (legacy PENDING/SENT/FAILED
        values may still exist on old rows from before this change).
      - delivery_status, delivery_provider, provider_message_id,
        provider_response, attempt_count, delivered_at, bounced_at,
        opened_at, error_message: legacy email-delivery-tracking fields,
        no longer written by new code, left in place read-only.
    """

    __tablename__ = "parent_report_email_logs"
    id = Column(String, primary_key=True, default=uuid_str)
    student_id = Column(String, ForeignKey("students.id", ondelete="SET NULL"), nullable=True, index=True)
    student_code = Column(String(50), nullable=True)
    module_code = Column(String(50), nullable=True)
    level_code = Column(String(50), nullable=True)
    recipient_email = Column(String(150), nullable=False)
    recipient_type = Column(String(30), nullable=False)
    file_name = Column(String(255), nullable=True)
    status = Column(String(30), default="PENDING", nullable=False)
    delivery_status = Column(String(30), default="QUEUED", nullable=False)
    delivery_provider = Column(String(50), nullable=True)
    provider_message_id = Column(String(255), nullable=True)
    provider_response = Column(Text, nullable=True)
    attempt_count = Column(Integer, default=0, nullable=False)
    sent_by_user_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    last_attempt_at = Column(DateTime(timezone=True), nullable=True)
    delivered_at = Column(DateTime(timezone=True), nullable=True)
    bounced_at = Column(DateTime(timezone=True), nullable=True)
    opened_at = Column(DateTime(timezone=True), nullable=True)
    error_message = Column(Text, nullable=True)
    published_to_teacher_at = Column(DateTime(timezone=True), nullable=True)
    published_by_user_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    assessment_title = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    student = relationship("Student")
    sent_by = relationship("User", foreign_keys=[sent_by_user_id])
    published_by = relationship("User", foreign_keys=[published_by_user_id])


class ParentReportDeliveryEvent(Base):
    __tablename__ = "parent_report_delivery_events"
    id = Column(String, primary_key=True, default=uuid_str)
    delivery_log_id = Column(String, ForeignKey("parent_report_email_logs.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(50), nullable=False)
    status = Column(String(30), nullable=False)
    provider = Column(String(50), nullable=True)
    provider_message_id = Column(String(255), nullable=True)
    provider_response = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    delivery_log = relationship("ParentReportEmailLog")


class AchievementBadge(Base):
    __tablename__ = "achievement_badges"
    id = Column(String, primary_key=True, default=uuid_str)
    code = Column(String(50), nullable=False)
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=False)
    icon_name = Column(String(50), nullable=False)
    tier = Column(String(30), nullable=False, default="BASE")
    required_count = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('code', 'tier', name='uix_badge_code_tier'),
    )

class StudentBadge(Base):
    __tablename__ = "student_badges"
    id = Column(String, primary_key=True, default=uuid_str)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    badge_id = Column(String, ForeignKey("achievement_badges.id", ondelete="CASCADE"), nullable=False, index=True)
    unlocked_at = Column(DateTime(timezone=True), server_default=func.now())

    student = relationship("Student")
    badge = relationship("AchievementBadge")

    __table_args__ = (UniqueConstraint("student_id", "badge_id", name="uq_student_badge"),)

class StudentAchievementStat(Base):
    __tablename__ = "student_achievement_stats"
    id = Column(String, primary_key=True, default=uuid_str)
    student_id = Column(String, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    stat_name = Column(String(50), nullable=False)
    stat_value = Column(Integer, default=0, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    student = relationship("Student")

    __table_args__ = (UniqueConstraint("student_id", "stat_name", name="uq_student_achievement_stat"),)


class UserEconomy(Base):
    __tablename__ = "user_economy"
    id = Column(String, primary_key=True, default=uuid_str)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    current_xp = Column(Integer, default=0, nullable=False)
    current_rank_tier = Column(String(50), default="COPPER_V", nullable=False)
    coin_balance = Column(Integer, default=0, nullable=False)
    lifetime_coins_earned = Column(Integer, default=0, nullable=False)
    quantum_fragments = Column(Integer, default=0, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User")


class EconomyTransaction(Base):
    __tablename__ = "economy_transactions"
    id = Column(String, primary_key=True, default=uuid_str)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    transaction_type = Column(String(50), nullable=False) # EARN, SPEND, REFUND
    amount_xp = Column(Integer, default=0, nullable=False)
    amount_coins = Column(Integer, default=0, nullable=False)
    source_action = Column(String(100), nullable=False) # DAILY_LOGIN, DPS_COMPLETE, MOCK_EXAM, LOOT_DROP
    reference_id = Column(String, nullable=True, index=True) # E.g., Assessment ID to prevent dupe rewarding
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User")


class CollectiblesDictionary(Base):
    __tablename__ = "collectibles_dictionary"
    id = Column(String, primary_key=True, default=uuid_str)
    name = Column(String(150), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    rarity = Column(String(50), nullable=False) # COMMON, UNCOMMON, RARE, EPIC, LEGENDARY, MYTHIC
    type = Column(String(50), nullable=False, server_default='AVATAR') # AVATAR, TITLE, BANNER, CHARM, COINS, BADGE
    series = Column(String(100), nullable=True) # E.g., 'The Voidborn Relics'
    model_3d_url = Column(Text, nullable=True)
    image_url = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class UserCollectibles(Base):
    __tablename__ = "user_collectibles"
    id = Column(String, primary_key=True, default=uuid_str)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    collectible_id = Column(String, ForeignKey("collectibles_dictionary.id", ondelete="CASCADE"), nullable=False, index=True)
    acquired_via = Column(String(100), nullable=True) # E.g., 'LEGENDARY_ALPHA_PACK'
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User")
    collectible = relationship("CollectiblesDictionary")

class UserLootbox(Base):
    __tablename__ = "user_lootboxes"
    id = Column(String, primary_key=True, default=uuid_str)
    user_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    box_type = Column(String(50), nullable=False) # ALPHA_PACK, ELITE_CHEST, OMEGA_CAPSULE, CHAMPION_RELIQUARY
    acquired_via = Column(String(100), nullable=True) # Reason for reward
    is_opened = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    opened_at = Column(DateTime(timezone=True), nullable=True)
    
    user = relationship("User")
