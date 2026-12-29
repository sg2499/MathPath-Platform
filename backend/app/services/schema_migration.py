from sqlalchemy import inspect, text
from app.database import engine

USER_COLUMNS = {
    "photo_url": "TEXT",
    "failed_login_attempts": "INTEGER DEFAULT 0 NOT NULL",
    "locked_until": "TIMESTAMP",
    "password_changed_at": "TIMESTAMP",
    "last_active_at": "TIMESTAMP",
    # 2026-07-21 security audit, Phase 2.
    "session_invalidated_at": "TIMESTAMP",
    "totp_secret": "TEXT",
    "totp_pending_secret": "TEXT",
    "totp_enabled": "BOOLEAN DEFAULT FALSE NOT NULL",
    "totp_backup_codes_json": "TEXT",
    # 2026-10-12: last real interaction (idle sign-out for teachers/students).
    "last_interaction_at": "TIMESTAMP",
}


def ensure_user_columns() -> None:
    """SQLite-safe user table migration for account-level profile photos."""
    inspector = inspect(engine)
    if "users" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("users")}
    missing = [(name, ddl) for name, ddl in USER_COLUMNS.items() if name not in existing]
    if not missing:
        return

    with engine.begin() as connection:
        for name, ddl in missing:
            connection.execute(text(f"ALTER TABLE users ADD COLUMN {name} {ddl}"))


STUDENT_COLUMNS = {
    # 2026-10-14: demo / test accounts (see app/services/demo_students.py).
    "is_demo": "BOOLEAN DEFAULT FALSE NOT NULL",
    "custom_id": "VARCHAR(80)",
    "teacher": "VARCHAR(150)",
    "admission_date": "VARCHAR(30)",
    "dob": "VARCHAR(30)",
    "gender": "VARCHAR(30)",
    "blood_group": "VARCHAR(30)",
    "interest": "VARCHAR(255)",
    "photo_url": "TEXT",
    "signature_url": "TEXT",
    "present_address": "TEXT",
    "permanent_address": "TEXT",
    "school_name": "VARCHAR(255)",
    "school_area": "VARCHAR(255)",
    "section": "VARCHAR(50)",
    "father_name": "VARCHAR(150)",
    "father_occupation": "VARCHAR(150)",
    "father_mobile": "VARCHAR(30)",
    "father_email": "VARCHAR(150)",
    "father_whatsapp": "VARCHAR(30)",
    "mother_name": "VARCHAR(150)",
    "mother_occupation": "VARCHAR(150)",
    "mother_mobile": "VARCHAR(30)",
    "mother_email": "VARCHAR(150)",
    "mother_whatsapp": "VARCHAR(30)",
}


def ensure_student_profile_columns() -> None:
    """Small SQLite-safe migration for local development.

    Base.metadata.create_all creates new tables but does not alter existing ones.
    This helper adds the Phase 2A.1 student-profile columns to an existing
    local SQLite DB without requiring Alembic yet.
    """
    inspector = inspect(engine)
    if "students" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("students")}
    missing = [(name, ddl) for name, ddl in STUDENT_COLUMNS.items() if name not in existing]
    if not missing:
        return

    with engine.begin() as connection:
        for name, ddl in missing:
            connection.execute(text(f"ALTER TABLE students ADD COLUMN {name} {ddl}"))


TEACHER_COLUMNS = {
    "teacher_code": "VARCHAR(50)",
    "designation": "VARCHAR(120)",
    "subject_specialization": "VARCHAR(150)",
    "qualification": "VARCHAR(150)",
    "joining_date": "VARCHAR(30)",
    "address": "TEXT",
    "notes": "TEXT",
    "photo_url": "TEXT",
    "signature_url": "TEXT",
}


def ensure_teacher_columns() -> None:
    """SQLite-safe teacher table migration for Phase 2B."""
    inspector = inspect(engine)
    if "teachers" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("teachers")}
    missing = [(name, ddl) for name, ddl in TEACHER_COLUMNS.items() if name not in existing]
    if not missing:
        return

    with engine.begin() as connection:
        for name, ddl in missing:
            connection.execute(text(f"ALTER TABLE teachers ADD COLUMN {name} {ddl}"))


def ensure_student_teacher_id_column() -> None:
    """Add teacher_id mapping to existing students table."""
    inspector = inspect(engine)
    if "students" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("students")}
    if "teacher_id" in existing:
        return

    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE students ADD COLUMN teacher_id VARCHAR"))

def ensure_user_economy_columns() -> None:
    """Ensure quantum_fragments is added to user_economy if it exists."""
    inspector = inspect(engine)
    if "user_economy" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("user_economy")}
    if "quantum_fragments" not in existing:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE user_economy ADD COLUMN quantum_fragments INTEGER NOT NULL DEFAULT 0"))


def ensure_competition_mock_attempt_gamification_column() -> None:
    """Self-heal safety net for gamification_processed_at (see matching Alembic migration).

    Renders/deploys don't always run `alembic upgrade head` reliably, so this
    project's convention is to also defensively add new columns at startup.
    This one specifically gates the mock-completion side-effects (student /
    teacher / admin notifications, XP + coin award, badge evaluation) so they
    run exactly once per attempt no matter which code path first completes it.
    """
    inspector = inspect(engine)
    if "competition_mock_attempts" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("competition_mock_attempts")}
    if "gamification_processed_at" not in existing:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE competition_mock_attempts ADD COLUMN gamification_processed_at TIMESTAMP"))


def ensure_attempt_notification_processed_column() -> None:
    """Self-heal safety net for attempts.notification_processed_at (see matching
    Alembic migration bfa28b9fc380).

    Same convention as ensure_competition_mock_attempt_gamification_column()
    above. This one gates the practice/DPS attempt completion notification
    (and its retry-assignment notification, if any) so it runs exactly once
    per attempt no matter which code path first completes it -- including
    the lazy-auto-submit fallback triggered by a plain GET after the timer's
    already expired server-side, which previously never notified anyone.
    """
    inspector = inspect(engine)
    if "attempts" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("attempts")}
    if "notification_processed_at" not in existing:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE attempts ADD COLUMN notification_processed_at TIMESTAMP"))


def ensure_assessment_attempt_notification_processed_column() -> None:
    """Self-heal safety net for assessment_attempts.notification_processed_at
    (see matching Alembic migration a1e6838c5ea3).

    Same convention as the two functions above. Also backs the new
    lazy-auto-submit safety net on assessment attempts, which previously had
    none at all -- an assessment whose auto-submit call never reached the
    server (tab closed at time-up, crash, dropped network) would stay
    IN_PROGRESS forever with no way to self-heal.
    """
    inspector = inspect(engine)
    if "assessment_attempts" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("assessment_attempts")}
    if "notification_processed_at" not in existing:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE assessment_attempts ADD COLUMN notification_processed_at TIMESTAMP"))


def ensure_attempt_punctuality_status_column() -> None:
    """Self-heal safety net for attempts.punctuality_status (see matching
    Alembic migration 6357865120b5).

    Same convention as the other ensure_*_column() functions in this file.
    Backfills existing rows to 'NOT_SCHEDULED' -- correct and harmless for
    every DPS attempt that predates the punctuality feature, since none of
    them have a comparable "unlock day" to have been on time against.
    """
    inspector = inspect(engine)
    if "attempts" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("attempts")}
    with engine.begin() as connection:
        if "punctuality_status" not in existing:
            connection.execute(text("ALTER TABLE attempts ADD COLUMN punctuality_status VARCHAR(20)"))
        connection.execute(text("UPDATE attempts SET punctuality_status = 'NOT_SCHEDULED' WHERE punctuality_status IS NULL"))


def ensure_attempt_gamification_processed_column() -> None:
    """Self-heal safety net for attempts.gamification_processed_at (see matching
    Alembic migration c2f7a9d3e451).

    Same convention as the other ensure_*_column() functions in this file.
    Gates the practice/DPS attempt's XP + coin award (EconomyService.
    evaluate_activity_performance) so it runs exactly once per attempt,
    independently of the notification claim above -- see the migration
    docstring for why these are two separate columns.
    """
    inspector = inspect(engine)
    if "attempts" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("attempts")}
    if "gamification_processed_at" not in existing:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE attempts ADD COLUMN gamification_processed_at TIMESTAMP"))


def ensure_assessment_attempt_gamification_processed_column() -> None:
    """Self-heal safety net for assessment_attempts.gamification_processed_at
    (see matching Alembic migration d4a1b8e6f723).

    Same convention as the other ensure_*_column() functions in this file.
    Gates the assessment attempt's XP + coin award, independently of the
    notification claim above.
    """
    inspector = inspect(engine)
    if "assessment_attempts" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("assessment_attempts")}
    if "gamification_processed_at" not in existing:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE assessment_attempts ADD COLUMN gamification_processed_at TIMESTAMP"))
    # 2026-11-02: the section-slide pauses (AssessmentAttempt.section_briefings_json).
    if "section_briefings_json" not in existing:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE assessment_attempts ADD COLUMN section_briefings_json TEXT"))


DPS_COLUMNS = {
    "publication_status": "VARCHAR(30) DEFAULT 'DRAFT'",
    "last_preview_seed": "TEXT",
    "published_seed": "TEXT",
    "published_at": "TIMESTAMP",
    "published_by_user_id": "VARCHAR",
}


def ensure_dps_publication_columns() -> None:
    """SQLite-safe DPS publication migration for Admin publishing governance."""
    inspector = inspect(engine)
    if "dps" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("dps")}
    missing = [(name, ddl) for name, ddl in DPS_COLUMNS.items() if name not in existing]
    if not missing:
        return

    with engine.begin() as connection:
        for name, ddl in missing:
            connection.execute(text(f"ALTER TABLE dps ADD COLUMN {name} {ddl}"))
        if "publication_status" not in existing:
            connection.execute(text("UPDATE dps SET publication_status = 'DRAFT' WHERE publication_status IS NULL"))


DPS_SECTION_COLUMNS = {
    "marks_per_question": "FLOAT",
}


def ensure_dps_section_marks_column() -> None:
    """SQLite/Postgres-safe migration adding DPSSection.marks_per_question.

    Nullable, no default -- every existing row gets NULL, which means "inherit
    DPS.marks_per_question" (today's scoring behavior, unchanged). Only IM's
    seed script (Concept Drill / Skill Stacker sections) ever sets a real
    value here; no other module is affected by this column existing.
    """
    inspector = inspect(engine)
    if "dps_sections" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("dps_sections")}
    missing = [(name, ddl) for name, ddl in DPS_SECTION_COLUMNS.items() if name not in existing]
    if not missing:
        return

    with engine.begin() as connection:
        for name, ddl in missing:
            connection.execute(text(f"ALTER TABLE dps_sections ADD COLUMN {name} {ddl}"))


# 2026-08-14: fixed curriculum overrides for the 3 documented enrollment
# paths (see docs/project-memory/PRODUCT_RULES.md "Curriculum Progression
# Paths"). Same-module sequencing and the IM -> MM boundary are derived
# automatically from display_order; these are the only 3 exceptions where
# "next module in display_order, first level" would be wrong -- YLM skips
# PM-L1 entirely, and BM skips straight to IM without ever touching PM.
#
# 2026-08-14, corrected same day: YLM was collapsed from a 3-level module
# (L1-L3) down to a single level (YLM-L1 only) by the 2026-08-12 curriculum
# change in seed_ylm_phase1.py (_delete_obsolete_levels() actively deletes
# any leftover YLM-L2/YLM-L3 rows on every startup -- matches BM/MM's
# one-level-per-module pattern now). The override below originally targeted
# "YLM-L3" on the assumption the old 3-level structure still existed, which
# meant it silently never fired (that level_code no longer exists) and a
# real student's parent report showed the generic "next module, first
# level" fallback (PM-L1) instead of the correct PM-L2. Caught from a live
# report Shailesh sent back. YLM-L1 is now both the first AND only/terminal
# level of the module, so the override key moves there.
LEVEL_PROGRESSION_OVERRIDES = {
    "YLM-L1": "PM-L2",
    "PM-L4": "IM-L1",
    "BM-L1": "IM-L1",
}


def ensure_level_next_level_id_column() -> None:
    """Add + self-heal levels.next_level_id, the single source of truth for
    "what level comes after this one" -- used by both the real Promote
    functionality (assessment_engine_service.NextLevelForLevel) and the
    parent report's "next destination" text, so the two can never disagree.

    Recomputed from scratch on every startup rather than backfilled once,
    so it self-heals if levels/modules are edited later. This deliberately
    avoids the fragile one-time-migration + inferred-path pattern that broke
    production in PR #410 (see PRODUCT_RULES.md) -- the column always exists
    with a safe default (NULL) even if this sync hasn't run yet, and
    NextLevelForLevel() falls back to same-module lookup if it's NULL.
    """
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "levels" not in tables or "modules" not in tables:
        return

    existing = {column["name"] for column in inspector.get_columns("levels")}
    if "next_level_id" not in existing:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE levels ADD COLUMN next_level_id VARCHAR"))

    with engine.begin() as connection:
        ModuleRows = connection.execute(
            text("SELECT id, module_code, display_order FROM modules WHERE is_active = TRUE")
        ).mappings().all()
        LevelRows = connection.execute(
            text("SELECT id, module_id, level_code, display_order, internal_level_number, next_level_id "
                 "FROM levels WHERE is_active = TRUE")
        ).mappings().all()

        if not ModuleRows or not LevelRows:
            return

        OrderedModules = sorted(
            ModuleRows,
            key=lambda ModuleRow: (int(ModuleRow["display_order"] or 0), str(ModuleRow["module_code"] or "")),
        )
        ModuleIndexById = {ModuleRow["id"]: Index for Index, ModuleRow in enumerate(OrderedModules)}

        LevelsByModuleId: dict[str, list] = {}
        for LevelRow in LevelRows:
            LevelsByModuleId.setdefault(LevelRow["module_id"], []).append(LevelRow)
        for ModuleId, LevelGroup in LevelsByModuleId.items():
            LevelsByModuleId[ModuleId] = sorted(
                LevelGroup,
                key=lambda LevelRow: (
                    int(LevelRow["display_order"] or 0),
                    int(LevelRow["internal_level_number"] or 0),
                    str(LevelRow["level_code"] or ""),
                ),
            )
        FirstLevelByModuleId = {
            ModuleId: LevelGroup[0] for ModuleId, LevelGroup in LevelsByModuleId.items() if LevelGroup
        }
        LevelIdByCode = {LevelRow["level_code"]: LevelRow["id"] for LevelRow in LevelRows}

        for ModuleId, OrderedLevelGroup in LevelsByModuleId.items():
            for Index, LevelRow in enumerate(OrderedLevelGroup):
                NextId = None
                if Index + 1 < len(OrderedLevelGroup):
                    NextId = OrderedLevelGroup[Index + 1]["id"]
                elif LevelRow["level_code"] in LEVEL_PROGRESSION_OVERRIDES:
                    NextId = LevelIdByCode.get(LEVEL_PROGRESSION_OVERRIDES[LevelRow["level_code"]])
                else:
                    ModuleIndex = ModuleIndexById.get(ModuleId)
                    if ModuleIndex is not None:
                        for NextModuleRow in OrderedModules[ModuleIndex + 1:]:
                            FirstLevelOfNextModule = FirstLevelByModuleId.get(NextModuleRow["id"])
                            if FirstLevelOfNextModule:
                                NextId = FirstLevelOfNextModule["id"]
                                break

                if LevelRow["next_level_id"] != NextId:
                    connection.execute(
                        text("UPDATE levels SET next_level_id = :next_id WHERE id = :level_id"),
                        {"next_id": NextId, "level_id": LevelRow["id"]},
                    )


ASSESSMENT_ASSIGNMENT_COLUMNS = {
    "assessment_assignment_type": "VARCHAR(30) DEFAULT 'ORIGINAL'",
    "source_assignment_id": "VARCHAR",
    "reattempt_approval_id": "VARCHAR",
    # 2026-11-02: the teacher-set date and time (see AssessmentAssignment).
    "scheduled_start_at": "TIMESTAMP",
}

ASSESSMENT_REATTEMPT_APPROVAL_COLUMNS = {
    "requested_by_user_id": "VARCHAR",
    "approved_by_user_id": "VARCHAR",
    "assessment_attempt_id": "VARCHAR",
    "reason": "TEXT",
    "admin_note": "TEXT",
    "next_attempt_number": "INTEGER",
    "approved_at": "TIMESTAMP",
    "used_at": "TIMESTAMP",
}


def ensure_assessment_reattempt_columns() -> None:
    """SQLite-safe migration for assessment re-attempt approval governance."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    if "assessment_assignments" in tables:
        existing = {column["name"] for column in inspector.get_columns("assessment_assignments")}
        missing = [(name, ddl) for name, ddl in ASSESSMENT_ASSIGNMENT_COLUMNS.items() if name not in existing]
        with engine.begin() as connection:
            for name, ddl in missing:
                connection.execute(text(f"ALTER TABLE assessment_assignments ADD COLUMN {name} {ddl}"))
            if "assessment_assignment_type" in existing or any(name == "assessment_assignment_type" for name, _ in missing):
                connection.execute(text("UPDATE assessment_assignments SET assessment_assignment_type = 'ORIGINAL' WHERE assessment_assignment_type IS NULL"))

    if "assessment_reattempt_approvals" in tables:
        existing = {column["name"] for column in inspector.get_columns("assessment_reattempt_approvals")}
        missing = [(name, ddl) for name, ddl in ASSESSMENT_REATTEMPT_APPROVAL_COLUMNS.items() if name not in existing]
        if missing:
            with engine.begin() as connection:
                for name, ddl in missing:
                    connection.execute(text(f"ALTER TABLE assessment_reattempt_approvals ADD COLUMN {name} {ddl}"))


def ensure_assessment_section_marks_columns() -> None:
    """2026-11-02: per-section marks set by the admin
    (assessment_blueprint_sections.marks_per_question) and each generated
    question's fixed marks (assessment_questions.marks). See Alembic
    c9d4e7f1a2b5."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    for table, column, ddl in (
        ("assessment_blueprint_sections", "marks_per_question", "INTEGER"),
        ("assessment_questions", "marks", "FLOAT"),
    ):
        if table not in tables:
            continue
        existing = {item["name"] for item in inspector.get_columns(table)}
        if column not in existing:
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))


def ensure_assessment_paper_marks_columns() -> None:
    """2026-12-09: assessments sat on paper in class. See Alembic
    e4c7a9b2d6f1."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    for table, column, ddl in (
        ("assessment_assignments", "sitting_mode", "VARCHAR(20) NOT NULL DEFAULT 'ONLINE'"),
        ("assessment_attempts", "sitting_mode", "VARCHAR(20) NOT NULL DEFAULT 'ONLINE'"),
        ("assessment_attempts", "paper_marks_json", "TEXT"),
        ("assessment_attempts", "recorded_by_user_id", "VARCHAR"),
        ("assessment_attempts", "paper_history_json", "TEXT"),
    ):
        if table not in tables:
            continue
        existing = {item["name"] for item in inspector.get_columns(table)}
        if column not in existing:
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))


def ensure_assessment_questions_lesson_id_nullable() -> None:
    """Relax assessment_questions.lesson_id to nullable.

    2026-08-05, Cowork verification session: alembic revision
    e5a2c9f14b7d (2026-07-22, "Add assessment_blueprint_sections, make
    assessment_questions.lesson_id nullable") was authored for exactly
    this column, but this deployment's actual DB was never migrated to
    it -- its stamped alembic_version predates that revision entirely,
    and Base.metadata.create_all() at startup only creates *missing*
    tables, it never alters an existing table's columns. The result:
    assessment_blueprint_sections existed (a brand-new table, so
    create_all() made it), but assessment_questions.lesson_id stayed
    NOT NULL from the table's original creation -- invisible until a
    section-wise assessment (IM/MM/PM) actually tried to INSERT a
    question with lesson_id=None, which threw a raw IntegrityError the
    global exception handler flattened into an opaque "Something went
    wrong" 500 with no trace of the real cause. Found while exhaustively
    verifying PM-L1's three workflows (DPS/assessments/mocks) end to end
    before a production push, per explicit instruction not to ship
    anything that would need reactive fixing later.

    Postgres path is a plain ALTER COLUMN. SQLite has no ALTER COLUMN
    at all, so it needs the same create-copy-swap rebuild alembic's own
    batch_alter_table does under the hood, preserving every column,
    constraint, and index exactly as they exist today.
    """
    inspector = inspect(engine)
    if "assessment_questions" not in inspector.get_table_names():
        return

    columns = {column["name"]: column for column in inspector.get_columns("assessment_questions")}
    lesson_id_column = columns.get("lesson_id")
    if lesson_id_column is None or lesson_id_column.get("nullable"):
        return  # Column missing (unexpected) or already nullable -- nothing to do.

    if engine.dialect.name == "sqlite":
        with engine.begin() as connection:
            connection.execute(text("PRAGMA foreign_keys=off"))
            connection.execute(text("ALTER TABLE assessment_questions RENAME TO assessment_questions_legacy_notnull"))
            connection.execute(
                text(
                    """
                    CREATE TABLE assessment_questions (
                        id VARCHAR NOT NULL,
                        assessment_version_id VARCHAR NOT NULL,
                        lesson_id VARCHAR,
                        question_number INTEGER NOT NULL,
                        lesson_question_number INTEGER NOT NULL,
                        display_type VARCHAR(50) NOT NULL,
                        question_text TEXT,
                        operands_json TEXT,
                        operators_json TEXT,
                        correct_answer TEXT NOT NULL,
                        explanation TEXT,
                        difficulty VARCHAR(50),
                        concept_tag VARCHAR(100),
                        source_type VARCHAR(50) NOT NULL,
                        source_reference_id VARCHAR,
                        seed TEXT NOT NULL,
                        metadata_json TEXT,
                        created_at DATETIME DEFAULT (CURRENT_TIMESTAMP),
                        PRIMARY KEY (id),
                        CONSTRAINT uq_assessment_version_question_number UNIQUE (assessment_version_id, question_number),
                        FOREIGN KEY(assessment_version_id) REFERENCES assessment_versions (id) ON DELETE CASCADE,
                        FOREIGN KEY(lesson_id) REFERENCES lessons (id)
                    )
                    """
                )
            )
            connection.execute(
                text(
                    """
                    INSERT INTO assessment_questions (
                        id, assessment_version_id, lesson_id, question_number, lesson_question_number,
                        display_type, question_text, operands_json, operators_json, correct_answer,
                        explanation, difficulty, concept_tag, source_type, source_reference_id, seed,
                        metadata_json, created_at
                    )
                    SELECT
                        id, assessment_version_id, lesson_id, question_number, lesson_question_number,
                        display_type, question_text, operands_json, operators_json, correct_answer,
                        explanation, difficulty, concept_tag, source_type, source_reference_id, seed,
                        metadata_json, created_at
                    FROM assessment_questions_legacy_notnull
                    """
                )
            )
            connection.execute(text("DROP TABLE assessment_questions_legacy_notnull"))
            connection.execute(text("CREATE INDEX ix_assessment_questions_assessment_version_id ON assessment_questions (assessment_version_id)"))
            connection.execute(text("CREATE INDEX ix_assessment_questions_lesson_id ON assessment_questions (lesson_id)"))
            connection.execute(text("PRAGMA foreign_keys=on"))
    else:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE assessment_questions ALTER COLUMN lesson_id DROP NOT NULL"))


def ensure_student_level_promotions_table() -> None:
    """SQLite-safe promotion history table for Admin-controlled level progression."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "student_level_promotions" in tables:
        return

    with engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS student_level_promotions (
                id VARCHAR PRIMARY KEY,
                student_id VARCHAR NOT NULL,
                student_code VARCHAR(50),
                from_module_id VARCHAR,
                from_module_code VARCHAR(20),
                from_level_id VARCHAR NOT NULL,
                from_level_code VARCHAR(50),
                to_module_id VARCHAR,
                to_module_code VARCHAR(20),
                to_level_id VARCHAR NOT NULL,
                to_level_code VARCHAR(50),
                assessment_assignment_id VARCHAR NOT NULL,
                assessment_attempt_id VARCHAR,
                assessment_result_id VARCHAR,
                score FLOAT,
                max_score FLOAT,
                percentage FLOAT,
                status VARCHAR(30) DEFAULT 'PROMOTED' NOT NULL,
                promoted_by_user_id VARCHAR,
                promoted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_student_level_promotion_assignment UNIQUE (student_id, assessment_assignment_id, from_level_id)
            )
        """))



ASSIGNMENT_ATTEMPT_CHAIN_COLUMNS = {
    "attempt_group_id": "VARCHAR",
    "source_assignment_id": "VARCHAR",
    "retry_attempt_number": "INTEGER DEFAULT 0",
    "assignment_source": "VARCHAR(30) DEFAULT 'ORIGINAL'",
    "auto_retry_limit": "INTEGER DEFAULT 2",
    "requires_manual_intervention": "BOOLEAN DEFAULT false",
    "manual_intervention_reason": "TEXT",
}

ATTEMPT_CHAIN_COLUMNS = {
    "attempt_group_id": "VARCHAR",
    "attempt_number": "INTEGER DEFAULT 0",
    "attempt_source": "VARCHAR(30) DEFAULT 'ORIGINAL'",
    "requires_manual_intervention": "BOOLEAN DEFAULT false",
    "cleared_at_attempt": "BOOLEAN DEFAULT false",
    "benchmark_status": "VARCHAR(30) DEFAULT 'PENDING'",
}


def ensure_assignment_attempt_chain_columns() -> None:
    """Add Phase 10.9.4A DPS attempt-chain fields to live databases safely."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    with engine.begin() as connection:
        if "assignments" in tables:
            existing = {column["name"] for column in inspector.get_columns("assignments")}
            for name, ddl in ASSIGNMENT_ATTEMPT_CHAIN_COLUMNS.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE assignments ADD COLUMN {name} {ddl}"))

            connection.execute(text("UPDATE assignments SET attempt_group_id = id WHERE attempt_group_id IS NULL"))
            connection.execute(text("UPDATE assignments SET retry_attempt_number = 0 WHERE retry_attempt_number IS NULL"))
            connection.execute(text("UPDATE assignments SET assignment_source = 'ORIGINAL' WHERE assignment_source IS NULL"))
            connection.execute(text("UPDATE assignments SET auto_retry_limit = 2 WHERE auto_retry_limit IS NULL OR auto_retry_limit > 2"))
            connection.execute(text("UPDATE assignments SET requires_manual_intervention = false WHERE requires_manual_intervention IS NULL"))

        if "attempts" in tables:
            existing = {column["name"] for column in inspector.get_columns("attempts")}
            for name, ddl in ATTEMPT_CHAIN_COLUMNS.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE attempts ADD COLUMN {name} {ddl}"))

            connection.execute(text("UPDATE attempts SET attempt_group_id = assignment_id WHERE attempt_group_id IS NULL AND assignment_id IS NOT NULL"))
            connection.execute(text("UPDATE attempts SET attempt_number = 0 WHERE attempt_number IS NULL"))
            connection.execute(text("UPDATE attempts SET attempt_source = 'ORIGINAL' WHERE attempt_source IS NULL"))
            connection.execute(text("UPDATE attempts SET requires_manual_intervention = false WHERE requires_manual_intervention IS NULL"))
            connection.execute(text("UPDATE attempts SET cleared_at_attempt = false WHERE cleared_at_attempt IS NULL"))
            connection.execute(text("UPDATE attempts SET benchmark_status = 'PENDING' WHERE benchmark_status IS NULL"))


def ensure_assignment_notified_at_column() -> None:
    """Self-heal safety net for assignments.notified_at.

    Same convention as ensure_attempt_notification_processed_column() above.
    Gates the weekly-scheduled DPS "sheet unlocked" notification (see
    NotifyMissedPracticeUnlocks() in practice_notification_service.py) so
    it fires exactly once per assignment no matter which code path first
    notices its start_time has arrived -- immediate creation-time notify,
    or the lazy catch-up check run from the notifications bell and the
    student assignment list.

    Every pre-existing row gets backfilled to notified_at = created_at the
    first time this column is added -- those assignments were already
    covered by the old creation-time-only notify path (or are simply old
    and already seen), so leaving them NULL would make the catch-up check
    misread the entire assignments table as "never notified" and blast
    every student with a flood of stale unlock notifications on the next
    deploy.
    """
    inspector = inspect(engine)
    if "assignments" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("assignments")}
    if "notified_at" in existing:
        return

    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE assignments ADD COLUMN notified_at TIMESTAMP"))
        # One-time backfill, guarded by the "already exists" return above so
        # this never re-runs and never touches a genuinely-pending future-
        # dated scheduled assignment created after this migration lands.
        connection.execute(text("UPDATE assignments SET notified_at = created_at WHERE notified_at IS NULL"))


def ensure_assignments_assigned_to_id_indexed() -> None:
    """2026-09-14 performance batch (Shailesh, via the hosting engineer's
    diagnosis: "apply indexes... make the queries faster"). assignments.
    assigned_to_id is filtered on directly in roughly a dozen hot-path
    queries (student dashboard, teacher rosters, admin reporting) but never
    carried an index -- every one of those queries did a full table scan of
    `assignments`, one of the largest, most heavily-written tables in the
    schema.

    This is also declared as `index=True` on the Assignment model
    (models.py) and shipped as an Alembic migration
    (b7c1e4f0a2d9_add_index_on_assignments_assigned_to_id.py) for anyone
    who does run `alembic upgrade head` against a properly-tracked DB (a
    fresh dev database, for instance). It is registered here, and called
    from main.py's on_startup() the same as every other ensure_* function,
    because that is documented (COWORK_HANDOFF.md, CLAUDE_CODE_STATUS.md
    2026-07-30/2026-08 entries) as the migration mechanism this repo's
    actual production deploy pipeline relies on -- Alembic has previously
    been confirmed to silently no-op against production here. `CREATE INDEX
    IF NOT EXISTS` is valid on both SQLite (tests/dev) and Postgres
    (production) and is a no-op if the index is already there, so this is
    safe to run unconditionally on every startup."""
    with engine.begin() as connection:
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_assignments_assigned_to_id ON assignments (assigned_to_id)"))


PARENT_REPORT_EMAIL_LOG_COLUMNS = {
    "delivery_status": "VARCHAR(30) DEFAULT 'QUEUED' NOT NULL",
    "delivery_provider": "VARCHAR(50)",
    "provider_message_id": "VARCHAR(255)",
    "provider_response": "TEXT",
    "attempt_count": "INTEGER DEFAULT 0 NOT NULL",
    "last_attempt_at": "TIMESTAMP",
    "delivered_at": "TIMESTAMP",
    "bounced_at": "TIMESTAMP",
    "opened_at": "TIMESTAMP",
    # Added when parent-report email delivery was replaced with admin-generated,
    # teacher-downloadable PDF reports. See ParentReportEmailLog docstring.
    "published_to_teacher_at": "TIMESTAMP",
    "published_by_user_id": "VARCHAR",
    # Assessment blueprint title captured at generation time (e.g. "YLM_TEST"),
    # so the teacher's Progress Reports tab can label each report without
    # re-deriving it live. Snapshot-of-generation, matching what the PDF
    # itself reflects -- see ParentReportEmailLog docstring.
    "assessment_title": "VARCHAR(255)",
}


def ensure_parent_report_email_logs_table() -> None:
    """SQLite-safe delivery log table for parent progress report emails."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as connection:
        if "parent_report_email_logs" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS parent_report_email_logs (
                    id VARCHAR PRIMARY KEY,
                    student_id VARCHAR,
                    student_code VARCHAR(50),
                    module_code VARCHAR(50),
                    level_code VARCHAR(50),
                    recipient_email VARCHAR(150) NOT NULL,
                    recipient_type VARCHAR(30) NOT NULL,
                    file_name VARCHAR(255),
                    status VARCHAR(30) DEFAULT 'PENDING' NOT NULL,
                    delivery_status VARCHAR(30) DEFAULT 'QUEUED' NOT NULL,
                    delivery_provider VARCHAR(50),
                    provider_message_id VARCHAR(255),
                    provider_response TEXT,
                    attempt_count INTEGER DEFAULT 0 NOT NULL,
                    sent_by_user_id VARCHAR,
                    sent_at TIMESTAMP,
                    last_attempt_at TIMESTAMP,
                    delivered_at TIMESTAMP,
                    bounced_at TIMESTAMP,
                    opened_at TIMESTAMP,
                    error_message TEXT,
                    published_to_teacher_at TIMESTAMP,
                    published_by_user_id VARCHAR,
                    assessment_title VARCHAR(255),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """))
        else:
            existing = {column["name"] for column in inspector.get_columns("parent_report_email_logs")}
            for name, ddl in PARENT_REPORT_EMAIL_LOG_COLUMNS.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE parent_report_email_logs ADD COLUMN {name} {ddl}"))

        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS parent_report_delivery_events (
                id VARCHAR PRIMARY KEY,
                delivery_log_id VARCHAR NOT NULL,
                event_type VARCHAR(50) NOT NULL,
                status VARCHAR(30) NOT NULL,
                provider VARCHAR(50),
                provider_message_id VARCHAR(255),
                provider_response TEXT,
                error_message TEXT,
                metadata_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))


def ensure_assessment_readiness_testing_overrides_table() -> None:
    """SQLite-safe Admin testing override table for assessment readiness gate restoration."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "assessment_readiness_testing_overrides" in tables:
        return

    with engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS assessment_readiness_testing_overrides (
                id VARCHAR PRIMARY KEY,
                student_id VARCHAR NOT NULL,
                student_code VARCHAR(50),
                module_id VARCHAR,
                module_code VARCHAR(50),
                module_name VARCHAR(150),
                level_id VARCHAR NOT NULL,
                level_code VARCHAR(50),
                level_name VARCHAR(150),
                status VARCHAR(30) DEFAULT 'ACTIVE' NOT NULL,
                reason TEXT,
                enabled_by_user_id VARCHAR,
                enabled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                disabled_by_user_id VARCHAR,
                disabled_at TIMESTAMP,
                used_for_assessment_assignment_id VARCHAR,
                used_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))



def ensure_assessment_attempt_remarks_table() -> None:
    """Create persisted assessment-attempt remarks table for Teacher/Admin feedback."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "assessment_attempt_remarks" in tables:
        return

    with engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS assessment_attempt_remarks (
                id VARCHAR PRIMARY KEY,
                assessment_attempt_id VARCHAR NOT NULL,
                remark_text TEXT NOT NULL,
                feedback_category VARCHAR(80) NOT NULL,
                feedback_variant VARCHAR(80) NOT NULL,
                feedback_tone VARCHAR(80) NOT NULL,
                score_band VARCHAR(80),
                created_by_user_id VARCHAR,
                created_by_role VARCHAR(30) NOT NULL,
                updated_by_user_id VARCHAR,
                deleted_by_user_id VARCHAR,
                deleted_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_assessment_attempt_remarks_attempt_active ON assessment_attempt_remarks (assessment_attempt_id, deleted_at)"))


def ensure_notifications_table() -> None:
    """SQLite-safe notification table for role-aware platform notifications."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "notifications" in tables:
        return

    with engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS notifications (
                id VARCHAR PRIMARY KEY,
                recipient_user_id VARCHAR NOT NULL,
                recipient_role VARCHAR(30) NOT NULL,
                actor_user_id VARCHAR,
                actor_role VARCHAR(30),
                student_id VARCHAR,
                teacher_id VARCHAR,
                module_id VARCHAR,
                level_id VARCHAR,
                lesson_id VARCHAR,
                dps_id VARCHAR,
                assessment_id VARCHAR,
                attempt_id VARCHAR,
                report_delivery_id VARCHAR,
                type VARCHAR(80) NOT NULL,
                category VARCHAR(40) NOT NULL,
                title VARCHAR(180) NOT NULL,
                message TEXT,
                target_route VARCHAR(255),
                target_tab VARCHAR(80),
                target_sub_tab VARCHAR(80),
                color_variant VARCHAR(40) DEFAULT 'INFO' NOT NULL,
                is_read BOOLEAN DEFAULT false NOT NULL,
                read_at TIMESTAMP,
                metadata_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_notifications_recipient_created ON notifications (recipient_user_id, created_at)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_notifications_recipient_read ON notifications (recipient_user_id, is_read)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_notifications_category ON notifications (category)"))


def ensure_competition_mock_tables() -> None:
    """Create isolated Competition Mock Practice tables without touching DPS or Assessment tables."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    with engine.begin() as connection:
        if "competition_mock_exams" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_mock_exams (
                    id VARCHAR PRIMARY KEY,
                    title VARCHAR(255) NOT NULL,
                    mock_code VARCHAR(80),
                    module_id VARCHAR NOT NULL,
                    level_id VARCHAR NOT NULL,
                    competition_scope VARCHAR(50) DEFAULT 'GENERAL' NOT NULL,
                    difficulty_band VARCHAR(50) DEFAULT 'COMPETITION' NOT NULL,
                    total_questions INTEGER NOT NULL,
                    total_marks FLOAT DEFAULT 100 NOT NULL,
                    marks_per_question FLOAT DEFAULT 1 NOT NULL,
                    duration_seconds INTEGER NOT NULL,
                    status VARCHAR(30) DEFAULT 'DRAFT' NOT NULL,
                    instructions TEXT,
                    syllabus_coverage_json TEXT,
                    generation_config_json TEXT,
                    created_by_user_id VARCHAR,
                    published_by_user_id VARCHAR,
                    published_at TIMESTAMP,
                    archived_at TIMESTAMP,
                    is_active BOOLEAN DEFAULT true NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT uq_competition_mock_level_code UNIQUE (level_id, mock_code)
                )
            """))

        if "competition_mock_questions" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_mock_questions (
                    id VARCHAR PRIMARY KEY,
                    mock_exam_id VARCHAR NOT NULL,
                    section_number INTEGER DEFAULT 1 NOT NULL,
                    section_title VARCHAR(255),
                    question_number INTEGER NOT NULL,
                    display_type VARCHAR(50) DEFAULT 'VERTICAL' NOT NULL,
                    question_text TEXT,
                    operands_json TEXT,
                    operators_json TEXT,
                    correct_answer TEXT NOT NULL,
                    explanation TEXT,
                    difficulty VARCHAR(50),
                    concept_family VARCHAR(100),
                    concept_tag VARCHAR(100),
                    source_type VARCHAR(50) DEFAULT 'COMPETITION_MOCK_ENGINE' NOT NULL,
                    source_reference_id VARCHAR,
                    seed TEXT,
                    marks FLOAT DEFAULT 1 NOT NULL,
                    metadata_json TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT uq_competition_mock_question_number UNIQUE (mock_exam_id, question_number)
                )
            """))

        if "competition_mock_question_options" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_mock_question_options (
                    id VARCHAR PRIMARY KEY,
                    mock_question_id VARCHAR NOT NULL,
                    option_label VARCHAR(1) NOT NULL,
                    option_value TEXT NOT NULL,
                    is_correct BOOLEAN DEFAULT false NOT NULL,
                    display_order INTEGER NOT NULL,
                    CONSTRAINT uq_competition_mock_option_label UNIQUE (mock_question_id, option_label)
                )
            """))

        if "competition_mock_assignments" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_mock_assignments (
                    id VARCHAR PRIMARY KEY,
                    mock_exam_id VARCHAR NOT NULL,
                    student_id VARCHAR NOT NULL,
                    teacher_id VARCHAR,
                    assigned_by_user_id VARCHAR,
                    status VARCHAR(30) DEFAULT 'ASSIGNED' NOT NULL,
                    current_attempt_number INTEGER DEFAULT 0 NOT NULL,
                    max_attempts INTEGER DEFAULT 1 NOT NULL,
                    assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    due_at TIMESTAMP,
                    instructions TEXT,
                    is_active BOOLEAN DEFAULT true NOT NULL,
                    CONSTRAINT uq_competition_mock_assignment_student UNIQUE (mock_exam_id, student_id)
                )
            """))

        if "competition_mock_attempts" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_mock_attempts (
                    id VARCHAR PRIMARY KEY,
                    mock_assignment_id VARCHAR NOT NULL,
                    mock_exam_id VARCHAR NOT NULL,
                    student_id VARCHAR NOT NULL,
                    attempt_number INTEGER NOT NULL,
                    status VARCHAR(30) DEFAULT 'IN_PROGRESS' NOT NULL,
                    started_at TIMESTAMP NOT NULL,
                    expires_at TIMESTAMP NOT NULL,
                    submitted_at TIMESTAMP,
                    duration_seconds INTEGER NOT NULL,
                    total_questions INTEGER DEFAULT 0 NOT NULL,
                    attempted_count INTEGER DEFAULT 0 NOT NULL,
                    correct_count INTEGER DEFAULT 0 NOT NULL,
                    wrong_count INTEGER DEFAULT 0 NOT NULL,
                    unanswered_count INTEGER DEFAULT 0 NOT NULL,
                    total_score FLOAT DEFAULT 0 NOT NULL,
                    max_score FLOAT DEFAULT 0 NOT NULL,
                    percentage FLOAT DEFAULT 0 NOT NULL,
                    performance_band VARCHAR(50),
                    time_taken_seconds INTEGER,
                    time_utilization_percentage FLOAT,
                    CONSTRAINT uq_competition_mock_attempt_number UNIQUE (mock_assignment_id, attempt_number)
                )
            """))

        if "competition_mock_attempt_answers" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_mock_attempt_answers (
                    id VARCHAR PRIMARY KEY,
                    mock_attempt_id VARCHAR NOT NULL,
                    mock_question_id VARCHAR NOT NULL,
                    selected_option_id VARCHAR,
                    selected_value TEXT,
                    is_correct BOOLEAN,
                    marks_awarded FLOAT DEFAULT 0 NOT NULL,
                    answered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT uq_competition_mock_attempt_question_answer UNIQUE (mock_attempt_id, mock_question_id)
                )
            """))

        if "competition_mock_result_summaries" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_mock_result_summaries (
                    id VARCHAR PRIMARY KEY,
                    mock_attempt_id VARCHAR NOT NULL UNIQUE,
                    mock_assignment_id VARCHAR NOT NULL,
                    mock_exam_id VARCHAR NOT NULL,
                    student_id VARCHAR NOT NULL,
                    score FLOAT DEFAULT 0 NOT NULL,
                    max_score FLOAT DEFAULT 100 NOT NULL,
                    percentage FLOAT DEFAULT 0 NOT NULL,
                    accuracy_percentage FLOAT DEFAULT 0 NOT NULL,
                    time_taken_seconds INTEGER,
                    time_utilization_percentage FLOAT,
                    performance_band VARCHAR(50) NOT NULL,
                    concept_strengths_json TEXT,
                    concept_weaknesses_json TEXT,
                    concept_performance_json TEXT,
                    recommendation_json TEXT,
                    completed_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """))

        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_mock_exams_level_status ON competition_mock_exams (level_id, status)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_mock_questions_exam_section ON competition_mock_questions (mock_exam_id, section_number)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_mock_assignments_student_status ON competition_mock_assignments (student_id, status)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_mock_assignments_exam ON competition_mock_assignments (mock_exam_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_mock_attempts_student ON competition_mock_attempts (student_id, submitted_at)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_mock_results_student ON competition_mock_result_summaries (student_id, completed_at)"))


def ensure_annual_competition_tables() -> None:
    """Create isolated Annual Competition (2026-09) tables.

    The real, single scheduled competition event (11 Oct 2026) -- distinct
    from the always-available Competition Mock practice tables above, and
    deliberately parallel to them rather than built on top of them. See
    docs/project-memory/annual-competition/REQUIREMENTS.md and
    .mathpath/packages/pkg-01-data-model.md.
    """
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    with engine.begin() as connection:
        if "competition_events" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_events (
                    id VARCHAR PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    status VARCHAR(30) DEFAULT 'DRAFT' NOT NULL,
                    competition_date TIMESTAMP NOT NULL,
                    results_release_at TIMESTAMP,
                    created_by_user_id VARCHAR,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """))

        if "competition_event_slots" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_event_slots (
                    id VARCHAR PRIMARY KEY,
                    event_id VARCHAR NOT NULL,
                    mode VARCHAR(30) NOT NULL,
                    slot_label VARCHAR(150),
                    scheduled_start_at TIMESTAMP NOT NULL,
                    scheduled_end_at TIMESTAMP NOT NULL,
                    applicable_level_codes_json TEXT,
                    is_active BOOLEAN DEFAULT true NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """))

        if "competition_event_level_papers" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_event_level_papers (
                    id VARCHAR PRIMARY KEY,
                    event_id VARCHAR NOT NULL,
                    competition_level_code VARCHAR(50) NOT NULL,
                    mock_exam_id VARCHAR,
                    status VARCHAR(30) DEFAULT 'PENDING' NOT NULL,
                    locked_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT uq_competition_event_level_paper UNIQUE (event_id, competition_level_code)
                )
            """))

        if "competition_event_section_timers" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_event_section_timers (
                    id VARCHAR PRIMARY KEY,
                    level_paper_id VARCHAR NOT NULL,
                    section_number INTEGER NOT NULL,
                    section_title VARCHAR(255),
                    mode VARCHAR(30),
                    time_limit_seconds INTEGER NOT NULL,
                    display_order INTEGER DEFAULT 0 NOT NULL,
                    CONSTRAINT uq_competition_event_section_timer UNIQUE (level_paper_id, section_number)
                )
            """))

        if "competition_event_assignments" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_event_assignments (
                    id VARCHAR PRIMARY KEY,
                    event_id VARCHAR NOT NULL,
                    student_id VARCHAR NOT NULL,
                    assigned_level_code VARCHAR(50) NOT NULL,
                    slot_id VARCHAR,
                    assignment_source VARCHAR(30) DEFAULT 'AUTO' NOT NULL,
                    overridden_by_user_id VARCHAR,
                    computed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    is_active BOOLEAN DEFAULT true NOT NULL,
                    CONSTRAINT uq_competition_event_assignment_student UNIQUE (event_id, student_id)
                )
            """))

        if "competition_event_attempts" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_event_attempts (
                    id VARCHAR PRIMARY KEY,
                    event_id VARCHAR NOT NULL,
                    assignment_id VARCHAR NOT NULL,
                    level_paper_id VARCHAR NOT NULL,
                    student_id VARCHAR NOT NULL,
                    attempt_number INTEGER DEFAULT 1 NOT NULL,
                    status VARCHAR(30) DEFAULT 'NOT_STARTED' NOT NULL,
                    session_token VARCHAR(100),
                    current_section_number INTEGER DEFAULT 1 NOT NULL,
                    started_at TIMESTAMP,
                    submitted_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT uq_competition_event_attempt_number UNIQUE (assignment_id, attempt_number)
                )
            """))

        if "competition_event_attempt_section_states" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_event_attempt_section_states (
                    id VARCHAR PRIMARY KEY,
                    attempt_id VARCHAR NOT NULL,
                    section_number INTEGER NOT NULL,
                    status VARCHAR(30) DEFAULT 'PENDING' NOT NULL,
                    time_limit_seconds INTEGER NOT NULL,
                    remaining_seconds_at_last_heartbeat INTEGER,
                    last_heartbeat_at TIMESTAMP,
                    started_at TIMESTAMP,
                    submitted_at TIMESTAMP,
                    CONSTRAINT uq_competition_event_attempt_section UNIQUE (attempt_id, section_number)
                )
            """))

        if "competition_event_results" not in tables:
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_event_results (
                    id VARCHAR PRIMARY KEY,
                    attempt_id VARCHAR NOT NULL UNIQUE,
                    event_id VARCHAR NOT NULL,
                    assignment_id VARCHAR NOT NULL,
                    student_id VARCHAR NOT NULL,
                    competition_level_code VARCHAR(50) NOT NULL,
                    score FLOAT DEFAULT 0 NOT NULL,
                    max_score FLOAT DEFAULT 0 NOT NULL,
                    percentage FLOAT DEFAULT 0 NOT NULL,
                    accuracy_percentage FLOAT DEFAULT 0 NOT NULL,
                    correct_count INTEGER DEFAULT 0 NOT NULL,
                    wrong_count INTEGER DEFAULT 0 NOT NULL,
                    unanswered_count INTEGER DEFAULT 0 NOT NULL,
                    time_taken_seconds INTEGER,
                    per_section_time_json TEXT,
                    rank INTEGER,
                    is_released BOOLEAN DEFAULT false NOT NULL,
                    released_at TIMESTAMP,
                    released_by_user_id VARCHAR,
                    computed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """))

        if "competition_event_attempt_answers" not in tables:
            # Package 5 (student live-attempt UI, answer capture) --
            # backfilled here alongside the retry-grants table below (both
            # added the same day while building REQUIREMENTS.md item 6):
            # this table has had a SQLAlchemy model
            # (CompetitionEventAttemptAnswer) and live runtime dependents
            # (Package 5's answer-save endpoint, Package 6's "first mistake"
            # tie-break) since Package 5 shipped, but was never added to
            # this safety net or to any Alembic migration -- only ever
            # created implicitly by Base.metadata.create_all() in tests. A
            # production deploy relying on this safety net (this codebase's
            # own comments elsewhere note `alembic upgrade head` has not
            # always been run reliably) would have hit "no such table" the
            # first time a student saved a competition answer. See the
            # matching Alembic migration
            # (7f3c9a1e5d02_add_annual_competition_retry_grants.py) for the
            # same backfill via the other path.
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_event_attempt_answers (
                    id VARCHAR PRIMARY KEY,
                    attempt_id VARCHAR NOT NULL,
                    mock_question_id VARCHAR NOT NULL,
                    selected_option_id VARCHAR,
                    selected_value TEXT,
                    is_correct BOOLEAN,
                    answered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT uq_competition_event_attempt_question_answer UNIQUE (attempt_id, mock_question_id)
                )
            """))

        if "competition_event_attempt_retry_grants" not in tables:
            # REQUIREMENTS.md outstanding item 6 -- the admin-only "technical
            # issue" single-retake override. See
            # CompetitionEventAttemptRetryGrant's own docstring in
            # app/models/models.py for the full design rationale (mirrors
            # AssignmentReattemptPermission's APPROVED -> USED lifecycle).
            connection.execute(text("""
                CREATE TABLE IF NOT EXISTS competition_event_attempt_retry_grants (
                    id VARCHAR PRIMARY KEY,
                    event_id VARCHAR NOT NULL,
                    assignment_id VARCHAR NOT NULL,
                    student_id VARCHAR NOT NULL,
                    granted_by_user_id VARCHAR,
                    reason TEXT NOT NULL,
                    status VARCHAR(30) DEFAULT 'APPROVED' NOT NULL,
                    used_attempt_id VARCHAR,
                    granted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    used_at TIMESTAMP
                )
            """))

        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_slots_event ON competition_event_slots (event_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_level_papers_event ON competition_event_level_papers (event_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_level_papers_mock_exam ON competition_event_level_papers (mock_exam_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_section_timers_paper ON competition_event_section_timers (level_paper_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_assignments_student ON competition_event_assignments (student_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_assignments_event ON competition_event_assignments (event_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_assignments_slot ON competition_event_assignments (slot_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempts_event ON competition_event_attempts (event_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempts_assignment ON competition_event_attempts (assignment_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempts_level_paper ON competition_event_attempts (level_paper_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempts_student ON competition_event_attempts (student_id, status)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempt_section_states_attempt ON competition_event_attempt_section_states (attempt_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_results_event ON competition_event_results (event_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_results_assignment ON competition_event_results (assignment_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_results_student ON competition_event_results (student_id, is_released)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempt_answers_attempt_id ON competition_event_attempt_answers (attempt_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempt_answers_mock_question_id ON competition_event_attempt_answers (mock_question_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempt_answers_selected_option_id ON competition_event_attempt_answers (selected_option_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempt_retry_grants_event_id ON competition_event_attempt_retry_grants (event_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempt_retry_grants_assignment_id ON competition_event_attempt_retry_grants (assignment_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempt_retry_grants_student_id ON competition_event_attempt_retry_grants (student_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempt_retry_grants_granted_by_user_id ON competition_event_attempt_retry_grants (granted_by_user_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_attempt_retry_grants_used_attempt_id ON competition_event_attempt_retry_grants (used_attempt_id)"))


def ensure_annual_competition_go_live_columns() -> None:
    """Self-heal safety net for Package 10's (go-live rollback plan) new
    columns -- see matching Alembic migration
    584eee85ebf0_add_annual_competition_suspend_and_void.py.

    `ensure_annual_competition_tables()` above only ever CREATEs these two
    tables if they don't already exist, so on any environment where they
    already exist (every environment that has run this epic's earlier
    packages) that function will never add these new columns -- the exact
    same gap class the retry-grants migration's own docstring already
    describes for a brand new table, just for columns on existing ones
    instead. Same convention as every other ensure_*_column() function in
    this file: additive only, safe to run on every startup.
    """
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    if "competition_events" in tables:
        existing = {column["name"] for column in inspector.get_columns("competition_events")}
        with engine.begin() as connection:
            if "attempts_suspended_at" not in existing:
                connection.execute(text("ALTER TABLE competition_events ADD COLUMN attempts_suspended_at TIMESTAMP"))
            if "suspension_reason" not in existing:
                connection.execute(text("ALTER TABLE competition_events ADD COLUMN suspension_reason TEXT"))
            if "suspended_by_user_id" not in existing:
                connection.execute(text("ALTER TABLE competition_events ADD COLUMN suspended_by_user_id VARCHAR"))
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_events_suspended_by_user_id ON competition_events (suspended_by_user_id)"))

    if "competition_event_results" in tables:
        existing = {column["name"] for column in inspector.get_columns("competition_event_results")}
        with engine.begin() as connection:
            if "is_voided" not in existing:
                connection.execute(text("ALTER TABLE competition_event_results ADD COLUMN is_voided BOOLEAN DEFAULT false NOT NULL"))
            if "voided_reason" not in existing:
                connection.execute(text("ALTER TABLE competition_event_results ADD COLUMN voided_reason TEXT"))
            if "voided_at" not in existing:
                connection.execute(text("ALTER TABLE competition_event_results ADD COLUMN voided_at TIMESTAMP"))
            if "voided_by_user_id" not in existing:
                connection.execute(text("ALTER TABLE competition_event_results ADD COLUMN voided_by_user_id VARCHAR"))
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_results_voided_by_user_id ON competition_event_results (voided_by_user_id)"))


def ensure_annual_competition_answer_text_column() -> None:
    """Self-heal safety net for Package 5's new typed-answer column -- see
    matching Alembic migration a1c7e4f92b6d_add_annual_competition_answer_
    selected_value.py.

    Point 8 (Shailesh, 2026-09-08): the Annual Competition attempt screen
    switched from MCQ picks to a typed answer box, matching DPS. Same
    additive-only, safe-to-run-on-every-startup convention as every other
    ensure_*_column() function in this file -- see
    ensure_annual_competition_go_live_columns()'s own docstring for why this
    is needed at all (CREATE TABLE IF NOT EXISTS never adds a column to a
    table that already exists)."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    if "competition_event_attempt_answers" in tables:
        existing = {column["name"] for column in inspector.get_columns("competition_event_attempt_answers")}
        with engine.begin() as connection:
            if "selected_value" not in existing:
                connection.execute(text("ALTER TABLE competition_event_attempt_answers ADD COLUMN selected_value TEXT"))


def ensure_annual_competition_practice_bank_columns() -> None:
    """Self-heal safety net for the Competition Practice feature's data
    model (Phase A) -- see matching Alembic migration
    ba2ef4da0cf9_add_annual_competition_practice_bank.py, and this file's
    own module docstring / test file docstring on why a real deploy cannot
    be trusted to have actually run `alembic upgrade head`:
    `ensure_annual_competition_tables()` only ever CREATEs these tables if
    they don't already exist, so on every environment that already ran this
    epic's earlier packages (i.e. every real deploy), that function alone
    would never add these new columns -- the same gap class
    ensure_annual_competition_go_live_columns() and
    ensure_assessment_questions_lesson_id_nullable() already exist to close
    for their own features.

    Three changes, matching the migration exactly:

    1. `competition_event_level_papers` gets `paper_kind` (OFFICIAL/PRACTICE)
       plus the assignment bookkeeping columns, and its old one-row-per-
       event+level UNIQUE constraint is dropped -- a practice bank needs many
       PRACTICE rows per event+level (see CompetitionEventLevelPaper's own
       model comment). Postgres-only: SQLite never has this constraint to
       drop in the first place (every SQLite user of this codebase is a test
       building the table fresh from today's ORM model, which no longer
       declares it), and SQLite's ALTER TABLE cannot drop a named constraint
       without a full table rebuild -- a real gap this additive-only file has
       never needed to close before, since every other ensure_*() here only
       ever adds columns/indexes/tables.
    2. `competition_event_attempts.assignment_id` becomes nullable (a
       PRACTICE attempt has no CompetitionEventAssignment) -- this one
       matters even on a fresh column-add: without it, the very first
       PRACTICE attempt ever started against a real (pre-existing, still
       NOT NULL) production column would fail its INSERT with a raw
       IntegrityError, the same failure mode
       ensure_assessment_questions_lesson_id_nullable's own docstring
       documents for lesson_id. SQLite is skipped for the same reason as (1)
       -- a fresh SQLite table already has it nullable.
    3. `competition_event_results.assignment_id` becomes nullable, same
       reasoning as (2).

    Foreign keys on the new assigned_student_id/assigned_by_user_id columns
    are deliberately NOT added here, matching this file's own established
    convention: ensure_annual_competition_go_live_columns() above adds
    suspended_by_user_id (also a users.id reference) without an FK
    constraint either -- self-heal only guarantees the column exists so
    application code doesn't crash on a missing column; enforcing
    referential integrity is left to the Alembic migration, if it is ever
    actually run.
    """
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    is_sqlite = engine.dialect.name == "sqlite"

    # 2026-10-07 (official-paper notifications): which level each student
    # was last notified about. Nullable, no default, no backfill: an existing
    # row simply reads as "not told yet".
    if "competition_event_assignments" in tables:
        existing = {column["name"] for column in inspector.get_columns("competition_event_assignments")}
        with engine.begin() as connection:
            if "notified_level_code" not in existing:
                connection.execute(text("ALTER TABLE competition_event_assignments ADD COLUMN notified_level_code VARCHAR(50)"))
            if "notified_at" not in existing:
                connection.execute(text("ALTER TABLE competition_event_assignments ADD COLUMN notified_at TIMESTAMP"))

    # 2026-10-08 (a slot per student): whether an admin chose the student's
    # slot, and which slot the student was last told about. When
    # notified_slot_id is first added it is filled from the current slot for
    # everyone already notified, so nobody is re-notified about a slot they
    # were already told. IF NOT EXISTS (Postgres): both backend workers run
    # this at boot; the backfill only fills NULLs, so running it twice is
    # harmless.
    if "competition_event_assignments" in tables:
        if_not_exists_slot = "" if is_sqlite else "IF NOT EXISTS "
        existing = {column["name"] for column in inspect(engine).get_columns("competition_event_assignments")}
        if "slot_chosen_by_admin" not in existing:
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE competition_event_assignments ADD COLUMN {if_not_exists_slot}slot_chosen_by_admin BOOLEAN"))
        if "notified_slot_id" not in existing:
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE competition_event_assignments ADD COLUMN {if_not_exists_slot}notified_slot_id VARCHAR"))
                connection.execute(
                    text(
                        "UPDATE competition_event_assignments SET notified_slot_id = slot_id "
                        "WHERE notified_level_code IS NOT NULL AND notified_slot_id IS NULL"
                    )
                )

    # 2026-10-07 (section screens): the two flags behind the screen shown
    # before each section. Nullable, no default, no backfill: an existing
    # row reads as "no screen", which is exactly how it behaved before.
    # IF NOT EXISTS (Postgres): both backend workers run this at boot, and
    # the slower one must not fail on a column the other has just added.
    if_not_exists = "" if is_sqlite else "IF NOT EXISTS "
    if "competition_event_attempts" in tables:
        existing = {column["name"] for column in inspector.get_columns("competition_event_attempts")}
        if "section_briefing_enabled" not in existing:
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE competition_event_attempts ADD COLUMN {if_not_exists}section_briefing_enabled BOOLEAN"))
    if "competition_event_attempt_section_states" in tables:
        existing = {column["name"] for column in inspector.get_columns("competition_event_attempt_section_states")}
        if "briefing_pending" not in existing:
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE competition_event_attempt_section_states ADD COLUMN {if_not_exists}briefing_pending BOOLEAN"))

    if "competition_event_level_papers" in tables:
        existing = {column["name"] for column in inspector.get_columns("competition_event_level_papers")}
        with engine.begin() as connection:
            if "paper_kind" not in existing:
                connection.execute(text("ALTER TABLE competition_event_level_papers ADD COLUMN paper_kind VARCHAR(20) DEFAULT 'OFFICIAL' NOT NULL"))
            if "assigned_student_id" not in existing:
                connection.execute(text("ALTER TABLE competition_event_level_papers ADD COLUMN assigned_student_id VARCHAR"))
            if "assigned_by_user_id" not in existing:
                connection.execute(text("ALTER TABLE competition_event_level_papers ADD COLUMN assigned_by_user_id VARCHAR"))
            if "assigned_at" not in existing:
                connection.execute(text("ALTER TABLE competition_event_level_papers ADD COLUMN assigned_at TIMESTAMP"))
            if "consumed_at" not in existing:
                connection.execute(text("ALTER TABLE competition_event_level_papers ADD COLUMN consumed_at TIMESTAMP"))
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_level_papers_assigned_student_id ON competition_event_level_papers (assigned_student_id)"))
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_competition_event_level_papers_assigned_by_user_id ON competition_event_level_papers (assigned_by_user_id)"))
            if not is_sqlite:
                connection.execute(text("ALTER TABLE competition_event_level_papers DROP CONSTRAINT IF EXISTS uq_competition_event_level_paper"))

    if "competition_event_attempts" in tables:
        existing = {column["name"] for column in inspector.get_columns("competition_event_attempts")}
        with engine.begin() as connection:
            if "attempt_type" not in existing:
                connection.execute(text("ALTER TABLE competition_event_attempts ADD COLUMN attempt_type VARCHAR(20) DEFAULT 'OFFICIAL' NOT NULL"))
            if not is_sqlite:
                connection.execute(text("ALTER TABLE competition_event_attempts ALTER COLUMN assignment_id DROP NOT NULL"))

    if "competition_event_results" in tables:
        existing = {column["name"] for column in inspector.get_columns("competition_event_results")}
        with engine.begin() as connection:
            if "attempt_type" not in existing:
                connection.execute(text("ALTER TABLE competition_event_results ADD COLUMN attempt_type VARCHAR(20) DEFAULT 'OFFICIAL' NOT NULL"))
            if not is_sqlite:
                connection.execute(text("ALTER TABLE competition_event_results ALTER COLUMN assignment_id DROP NOT NULL"))


def ensure_annual_competition_practice_event_decoupling() -> None:
    """Self-heal safety net matching Alembic migration
    d4f81a2c9e17_decouple_annual_competition_practice_from_event.py --
    same "production deploys don't reliably run alembic upgrade head" gap
    class as every other ensure_*() in this file.

    2026-09-12 (Shailesh, Competition Practice feature): practice papers/
    attempts/results no longer belong to any CompetitionEvent at all. The
    ORM model's event_id columns on the three affected tables are now
    nullable (see CompetitionEventLevelPaper/CompetitionEventAttempt/
    CompetitionEventResult's own model comments), but a real deploy that
    already created these tables under the OLD NOT NULL shape would reject
    the very first PRACTICE row that tries to leave event_id unset with a
    raw IntegrityError -- the same failure mode this file's other
    ALTER COLUMN ... DROP NOT NULL self-heals already guard against
    (ensure_annual_competition_practice_bank_columns's assignment_id,
    ensure_assessment_questions_lesson_id_nullable's lesson_id).

    Postgres-only, same reasoning as every other DROP NOT NULL branch in
    this file: SQLite is always a fresh test database built from today's
    ORM model (already nullable), and SQLite's ALTER COLUMN cannot drop a
    NOT NULL constraint without a full table rebuild.
    """
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    is_sqlite = engine.dialect.name == "sqlite"
    if is_sqlite:
        return

    for table_name in ("competition_event_level_papers", "competition_event_attempts", "competition_event_results"):
        if table_name not in tables:
            continue
        with engine.begin() as connection:
            connection.execute(text(f"ALTER TABLE {table_name} ALTER COLUMN event_id DROP NOT NULL"))


def ensure_mock_notifications_fixed() -> None:
    import re
    from app.database import SessionLocal
    from app.models.models import Notification
    
    db = SessionLocal()
    try:
        notifications = db.query(Notification).filter(Notification.message.like('%Score:%')).all()
        pattern = re.compile(r"Score: (\d+(?:\.\d+)?)/(\d+(?:\.\d+)?) \((\d+(?:\.\d+)?)%\)")
        
        updated_count = 0
        for n in notifications:
            def replacer(match):
                score = int(round(float(match.group(1))))
                max_score = int(round(float(match.group(2))))
                pct = int(round(float(match.group(3))))
                return f"Score: {score}/{max_score} ({pct}%)"
            
            new_message, num_subs = pattern.subn(replacer, n.message)
            if num_subs > 0 and new_message != n.message:
                n.message = new_message
                updated_count += 1
                
        if updated_count > 0:
            db.commit()
            print(f"Fixed {updated_count} mock notifications.")
    except Exception as e:
        print(f"Error fixing mock notifications: {e}")
    finally:
        db.close()

def ensure_mock_wording_updated() -> None:
    """One-time text fix (2026-11-09, Shailesh: "rename the normal Mock
    flows to Mock only and remove the competition wording ... yes update
    the existing mocks as well"). In regular mock papers only -- never an
    Annual Competition paper -- the saved instructions' "Competition-style
    mock practice" becomes "Mock practice", and an auto-made title
    "<LEVEL> Competition Mock Practice <date>" becomes "<LEVEL> Mock
    Practice <date>". Titles an admin wrote, questions, marks and results
    are not touched. Safe to run on every start: once a phrase is gone
    nothing matches again."""
    import re
    from app.database import SessionLocal
    from app.models import CompetitionMockExam
    from app.services.mock_paper_scope import MockPaperCondition

    # Exactly the auto-made shape "<LEVEL CODE> Competition Mock Practice
    # <dd Mon YYYY HH:MM>", so a title an admin typed is never changed.
    AutoTitle = re.compile(r"^([A-Z]+-L\d+) Competition Mock Practice (\d{2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2})$")
    db = SessionLocal()
    try:
        Changed = 0
        Rows = (
            db.query(CompetitionMockExam)
            .filter(MockPaperCondition())
            .filter(
                (CompetitionMockExam.instructions.like("%Competition-style mock practice%"))
                | (CompetitionMockExam.title.like("% Competition Mock Practice %"))
            )
            .all()
        )
        for Exam in Rows:
            Touched = False
            if Exam.instructions and "Competition-style mock practice" in Exam.instructions:
                Exam.instructions = Exam.instructions.replace("Competition-style mock practice", "Mock practice")
                Touched = True
            Match = AutoTitle.match(Exam.title or "")
            if Match:
                Exam.title = f"{Match.group(1)} Mock Practice {Match.group(2)}"
                Touched = True
            Changed += 1 if Touched else 0
        if Changed:
            db.commit()
            print(f"Updated mock wording on {Changed} mock papers.")
    except Exception as e:
        db.rollback()
        print(f"Error updating mock wording: {e}")
    finally:
        db.close()


def ensure_mock_accuracy_fixed() -> None:
    """Fixes the historical mock attempt accuracy percentages directly on startup."""
    try:
        with engine.begin() as connection:
            connection.execute(text("""
                UPDATE competition_mock_result_summaries
                SET accuracy_percentage = (
                    SELECT ROUND((CAST(cma.correct_count AS FLOAT) / 
                        CASE 
                            WHEN cma.total_questions > 0 THEN cma.total_questions 
                            WHEN (COALESCE(cma.attempted_count, 0) + COALESCE(cma.unanswered_count, 0)) > 0 THEN (COALESCE(cma.attempted_count, 0) + COALESCE(cma.unanswered_count, 0))
                            ELSE 100 
                        END) * 100)
                    FROM competition_mock_attempts cma
                    WHERE cma.id = competition_mock_result_summaries.mock_attempt_id
                )
                WHERE EXISTS (
                    SELECT 1 FROM competition_mock_attempts cma WHERE cma.id = competition_mock_result_summaries.mock_attempt_id AND cma.correct_count IS NOT NULL
                )
            """))
    except Exception as e:
        print(f"Failed to fix mock accuracy: {e}")

def ensure_mock_gamification_tables() -> None:
    from app.models.models import AchievementBadge, StudentBadge, StudentAchievementStat
    from app.database import engine
    from sqlalchemy import text, inspect
    
    inspector = inspect(engine)
    if "achievement_badges" in inspector.get_table_names():
        with engine.connect() as connection:
            try:
                # To be 100% sure we don't have the bad unique=True constraint, we check for our new composite index.
                # If we can't find it, we just wipe the gamification tables and let create_all recreate them.
                # Gamification is a brand new feature so these tables are empty in production anyway.
                if engine.dialect.name == "sqlite":
                    res = connection.execute(text("PRAGMA index_list('achievement_badges')")).fetchall()
                    has_new_index = any("uix_badge_code_tier" in str(r) for r in res)
                else:
                    # PostgreSQL
                    res = connection.execute(text("SELECT indexname FROM pg_indexes WHERE tablename = 'achievement_badges'")).fetchall()
                    has_new_index = any("uix_badge_code_tier" in str(r) for r in res)
                
                if not has_new_index:
                    with connection.begin():
                        connection.execute(text("DROP TABLE IF EXISTS student_badges CASCADE" if engine.dialect.name != "sqlite" else "DROP TABLE IF EXISTS student_badges"))
                        connection.execute(text("DROP TABLE IF EXISTS student_achievement_stats CASCADE" if engine.dialect.name != "sqlite" else "DROP TABLE IF EXISTS student_achievement_stats"))
                        connection.execute(text("DROP TABLE IF EXISTS achievement_badges CASCADE" if engine.dialect.name != "sqlite" else "DROP TABLE IF EXISTS achievement_badges"))
            except Exception as e:
                print(f"Error checking/dropping gamification tables: {e}")
            
    AchievementBadge.metadata.create_all(bind=engine, tables=[
        AchievementBadge.__table__,
        StudentBadge.__table__,
        StudentAchievementStat.__table__
    ])


def ensure_mock_gamification_rewards_retroactive() -> None:
    """Retroactively award XP, Coins, and Badges for existing mock submissions."""
    try:
        from app.database import SessionLocal
        from app.models.models import CompetitionMockResultSummary, Student, EconomyTransaction, UserEconomy, AchievementBadge
        from app.services.economy_service import EconomyService
        from app.services.achievements import AchievementEngine
        from app.services.notification_service import CreateNotification
        from sqlalchemy.orm import joinedload
        
        db = SessionLocal()
        try:
            # Check all existing summaries
            summaries = db.query(CompetitionMockResultSummary).options(joinedload(CompetitionMockResultSummary.mock_assignment)).all()
            for summary in summaries:
                # Check if XP was already awarded for this attempt
                existing_tx = db.query(EconomyTransaction).filter(
                    EconomyTransaction.source_action == f"MOCK_EXAM_SUBMISSION_{summary.mock_attempt_id}"
                ).first()
                
                student = db.query(Student).filter_by(id=summary.student_id).first()
                if not student or not student.user_id:
                    continue
                
                if not existing_tx:
                    # Award missing XP and Coins
                    try:
                        econ_result = EconomyService.evaluate_assignment_performance(
                            db=db,
                            user_id=student.user_id,
                            accuracy_percent=summary.percentage or 0.0,
                            base_xp=500,
                            assignment_id=summary.mock_assignment_id or "MOCK"
                        )
                    except Exception as e:
                        import logging
                        logging.error(f"Failed to retroactive award XP for {summary.id}: {e}")
                
                # Retroactively evaluate badges
                try:
                    # We pass the db session and it will check what badges they already have, and award new ones if needed
                    unlocked_badges = AchievementEngine.evaluate_mock_exam_submission(db, student.id, summary)
                    
                    for b in unlocked_badges:
                        try:
                            badge_id = b.get("id")
                            code = b.get("code")
                            tier = b.get("tier")
                            name = b.get("name")
                            description = b.get("description")
                            icon_name = b.get("icon_name", "Target")
                            
                            CreateNotification(
                                db,
                                recipient_user_id=student.user_id,
                                recipient_role="STUDENT",
                                type="BADGE_UNLOCKED",
                                category="GAMIFICATION",
                                title=f"New Badge Unlocked: {name}",
                                message=f"You unlocked the {tier} tier '{name}' badge for: {description}!",
                                target_route=f"/student/achievements?badge={code}_{tier}",
                                color_variant="PURPLE",
                                metadata={"badgeId": badge_id, "tier": tier, "code": code, "icon": icon_name}
                            )
                        except Exception as ne:
                            import logging
                            logging.error(f"Failed retroactive badge notif: {ne}")
                except Exception as e:
                    import logging
                    logging.error(f"Failed to retroactive gamify {summary.id}: {e}")
                    
            db.commit()
        except Exception as inner_e:
            db.rollback()
            import logging
            logging.error(f"Retroactive gamification failed: {inner_e}")
        finally:
            db.close()
    except Exception as e:
        import logging
        logging.error(f"Failed in ensure_mock_gamification_rewards_retroactive: {e}")


def ensure_payments_foundation() -> None:
    """2026-10-08 (Payments Phase 1). The new payments tables themselves are
    created by Base.metadata.create_all at startup; this adds the one column
    on an existing table (students.centre_id) and creates the default
    centres, business details and number sequences once.

    IF NOT EXISTS (Postgres): both backend workers run this at boot. No
    foreign key is added here, matching this file's convention (see
    ensure_annual_competition_go_live_columns); the model declares it for
    fresh databases."""
    from app.database import SessionLocal

    inspector = inspect(engine)
    if "students" in inspector.get_table_names():
        existing = {column["name"] for column in inspector.get_columns("students")}
        if "centre_id" not in existing:
            if_not_exists = "" if engine.dialect.name == "sqlite" else "IF NOT EXISTS "
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE students ADD COLUMN {if_not_exists}centre_id VARCHAR"))
                if engine.dialect.name != "sqlite":
                    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_students_centre_id ON students (centre_id)"))

    # 2026-10-08 (Payments Phase 3): discount applied to an invoice by
    # payments, kept beside paid_paise.
    if "payment_invoices" in inspector.get_table_names():
        existing = {column["name"] for column in inspector.get_columns("payment_invoices")}
        if "discount_paise" not in existing:
            if_not_exists = "" if engine.dialect.name == "sqlite" else "IF NOT EXISTS "
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE payment_invoices ADD COLUMN {if_not_exists}discount_paise INTEGER NOT NULL DEFAULT 0"))

    ensure_billing_rates_columns()
    ensure_billing_release2_columns()
    ensure_internal_use_column()

    from app.services.payments.setup_service import EnsurePaymentDefaults

    db = SessionLocal()
    try:
        EnsurePaymentDefaults(db)
        db.commit()
    except Exception:  # noqa: BLE001 -- a second worker racing the first must never stop the boot
        db.rollback()
    finally:
        db.close()

    # 2026-11-26 (billing Release 1): the new-admission monthly fees, made
    # once on a site that already bills ₹1,100 / ₹2,200 a month.
    from app.services.payments.billing_service import SeedNewAdmissionRates

    db = SessionLocal()
    try:
        SeedNewAdmissionRates(db)
        db.commit()
    except Exception:  # noqa: BLE001 -- a second worker racing the first must never stop the boot
        db.rollback()
    finally:
        db.close()

    # 2026-11-27 (billing Release 2): the article master filled in from the
    # fee items' names, the centres that hold stock, a Late Fee item, and
    # each existing invoice's type. Once; stock tracking stays off.
    from app.services.payments.articles_service import SeedArticles

    db = SessionLocal()
    try:
        SeedArticles(db)
        db.commit()
    except Exception:  # noqa: BLE001 -- a second worker racing the first must never stop the boot
        db.rollback()
    finally:
        db.close()


RELEASE2_COLUMNS = {
    "fee_items": (
        ("sku", "VARCHAR(40)"),
        ("article_kind", "VARCHAR(20)"),
        ("is_stock", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ("level_code", "VARCHAR(40)"),
        ("unit", "VARCHAR(20)"),
        ("cost_paise", "INTEGER"),
        ("in_kit", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ),
    "payment_centres": (
        ("holds_stock", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ("stock_from_centre_id", "VARCHAR"),
    ),
    "payment_invoices": (
        ("invoice_type", "VARCHAR(20)"),
        ("gross_paise", "INTEGER"),
        ("invoice_discount_paise", "INTEGER NOT NULL DEFAULT 0"),
        ("invoice_discount_type", "VARCHAR(10)"),
        ("invoice_discount_value", "INTEGER"),
        ("invoice_discount_reason", "TEXT"),
        ("discount_approved_by_user_id", "VARCHAR"),
        ("discount_approved_by_name", "VARCHAR(150)"),
        ("source_key", "VARCHAR(120)"),
        ("parent_invoice_id", "VARCHAR"),
        ("stock_centre_id", "VARCHAR"),
        ("line_count", "INTEGER NOT NULL DEFAULT 1"),
    ),
}
LIVE_SOURCE = "status <> 'CANCELLED' AND source_key IS NOT NULL"


def ensure_billing_release2_columns() -> None:
    """2026-11-27 (billing Release 2, Shailesh): the article fields on fee
    items, the stock fields on centres, and the new invoice fields (type,
    invoice discount, source key, late-fee parent, stock centre). The new
    tables (invoice lines, prices, stock, book queue) are made by
    create_all. Plus the rule of one live invoice per source key (one
    admission per student, one book per level, one late fee per invoice)."""
    import logging

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if_not_exists = "" if engine.dialect.name == "sqlite" else "IF NOT EXISTS "
    for table, columns in RELEASE2_COLUMNS.items():
        if table not in tables:
            continue
        existing = {column["name"] for column in inspector.get_columns(table)}
        for name, ddl in columns:
            if name not in existing:
                with engine.begin() as connection:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {if_not_exists}{name} {ddl}"))
    if "payment_invoices" in tables:
        indexes = {index["name"] for index in inspect(engine).get_indexes("payment_invoices")}
        try:
            with engine.begin() as connection:
                if "uq_payment_invoices_live_source" not in indexes:
                    connection.execute(text(f"CREATE UNIQUE INDEX {if_not_exists}uq_payment_invoices_live_source ON payment_invoices (source_key) WHERE {LIVE_SOURCE}"))
                if "ix_payment_invoices_invoice_type" not in indexes:
                    connection.execute(text(f"CREATE INDEX {if_not_exists}ix_payment_invoices_invoice_type ON payment_invoices (invoice_type)"))
                if "ix_payment_invoices_parent_invoice_id" not in indexes:
                    connection.execute(text(f"CREATE INDEX {if_not_exists}ix_payment_invoices_parent_invoice_id ON payment_invoices (parent_invoice_id)"))
        except Exception:  # noqa: BLE001 -- the second worker may have made them a moment ago
            logging.getLogger(__name__).info("Release 2 invoice indexes were not created by this worker.")


def ensure_internal_use_column() -> None:
    """2026-12-29 (Shailesh): stock taken for internal use. The entries'
    table is made by create_all; every stock read and every invoice with
    stock needs this column, so it must be here before the app serves."""
    inspector = inspect(engine)
    if "stock_movements" not in inspector.get_table_names():
        return
    if_not_exists = "" if engine.dialect.name == "sqlite" else "IF NOT EXISTS "
    with engine.begin() as connection:
        if "internal_use_id" not in {column["name"] for column in inspector.get_columns("stock_movements")}:
            connection.execute(text(f"ALTER TABLE stock_movements ADD COLUMN {if_not_exists}internal_use_id VARCHAR"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_stock_movements_internal_use_id ON stock_movements (internal_use_id)"))


def ensure_billing_rates_columns() -> None:
    """2026-11-26 (billing Release 1, Shailesh). Existing students keep ₹1,100
    (International ₹2,200); students admitted from 1 Dec 2026 pay ₹1,200
    (International ₹2,400). Adds the columns for the two new-rate fees, the
    cut-off date and a student's rate group, and the database rule of one
    monthly fee per student per month, whichever item it is.

    The rule's index is only made when no student already has two live
    monthly invoices for one month; otherwise the boot carries on and the
    check in the invoice generator still applies."""
    import logging

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if_not_exists = "" if engine.dialect.name == "sqlite" else "IF NOT EXISTS "
    if "payment_billing_settings" in tables:
        existing = {column["name"] for column in inspector.get_columns("payment_billing_settings")}
        for name, ddl in (
            ("india_new_fee_item_id", "VARCHAR"),
            ("international_new_fee_item_id", "VARCHAR"),
            ("new_rate_from", "VARCHAR(10)"),
            ("new_rates_seeded", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ):
            if name not in existing:
                with engine.begin() as connection:
                    connection.execute(text(f"ALTER TABLE payment_billing_settings ADD COLUMN {if_not_exists}{name} {ddl}"))
    if "payment_student_billing" in tables:
        existing = {column["name"] for column in inspector.get_columns("payment_student_billing")}
        if "rate_group" not in existing:
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE payment_student_billing ADD COLUMN {if_not_exists}rate_group VARCHAR(20)"))
    if "payment_invoices" in tables:
        indexes = {index["name"] for index in inspector.get_indexes("payment_invoices")}
        if "uq_payment_invoices_live_month" not in indexes:
            live = "billing_type = 'MONTHLY' AND status <> 'CANCELLED' AND period_key IS NOT NULL"
            with engine.begin() as connection:
                clashes = connection.execute(text(
                    f"SELECT COUNT(*) FROM (SELECT student_id, period_key FROM payment_invoices WHERE {live} GROUP BY student_id, period_key HAVING COUNT(*) > 1) AS twice"
                )).scalar() or 0
            if clashes:
                logging.getLogger(__name__).warning("Not adding uq_payment_invoices_live_month: %s student-months already have two live monthly invoices.", clashes)
            else:
                try:
                    with engine.begin() as connection:
                        connection.execute(text(f"CREATE UNIQUE INDEX {if_not_exists}uq_payment_invoices_live_month ON payment_invoices (student_id, period_key) WHERE {live}"))
                except Exception:  # noqa: BLE001 -- the second worker may have made it a moment ago
                    logging.getLogger(__name__).info("uq_payment_invoices_live_month was not created by this worker.")


def ensure_whatsapp_template_columns() -> None:
    """2026-11-30: editing the WhatsApp templates and making new ones on the
    platform. Adds the wording columns to whatsapp_template_states and the
    Marketing price to whatsapp_settings (the new whatsapp_broadcasts table
    comes from create_all)."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if_not_exists = "" if engine.dialect.name == "sqlite" else "IF NOT EXISTS "
    if "whatsapp_template_states" in tables:
        existing = {column["name"] for column in inspector.get_columns("whatsapp_template_states")}
        for name, ddl in (
            ("custom", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ("title", "VARCHAR(120)"),
            ("body", "TEXT"),
            ("footer", "VARCHAR(60)"),
            ("button_text", "VARCHAR(25)"),
            ("examples_json", "TEXT"),
            ("edits_json", "TEXT"),
            ("updated_by_user_id", "VARCHAR"),
            ("created_at", "TIMESTAMP WITH TIME ZONE" if engine.dialect.name != "sqlite" else "TIMESTAMP"),
            ("updated_at", "TIMESTAMP WITH TIME ZONE" if engine.dialect.name != "sqlite" else "TIMESTAMP"),
        ):
            if name not in existing:
                with engine.begin() as connection:
                    connection.execute(text(f"ALTER TABLE whatsapp_template_states ADD COLUMN {if_not_exists}{name} {ddl}"))
    if "whatsapp_settings" in tables:
        existing = {column["name"] for column in inspector.get_columns("whatsapp_settings")}
        if "marketing_rate_milli_paise" not in existing:
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE whatsapp_settings ADD COLUMN {if_not_exists}marketing_rate_milli_paise INTEGER NOT NULL DEFAULT 78460"))


def ensure_reward_tier_column() -> None:
    """2026-12-09 (coins by progress): reward_items.tier, 1 to 4. When the
    column is first added, each reward takes the tier its price falls in
    (coin_rules.TierForPrice): up to 2,800 tier 1, up to 3,900 tier 2, up to
    5,300 tier 3, above that tier 4. An admin can change any of them later."""
    inspector = inspect(engine)
    if "reward_items" not in set(inspector.get_table_names()):
        return
    existing = {column["name"] for column in inspector.get_columns("reward_items")}
    if "tier" in existing:
        return
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE reward_items ADD COLUMN tier INTEGER NOT NULL DEFAULT 1"))
        connection.execute(text(
            "UPDATE reward_items SET tier = CASE WHEN price_coins <= 2800 THEN 1 WHEN price_coins <= 3900 THEN 2 "
            "WHEN price_coins <= 5300 THEN 3 ELSE 4 END"
        ))


def ensure_pay_details_columns() -> None:
    """2026-12-02: the business's UPI ID and bank account on unpaid invoices,
    confirmed by the office. Adds them to payment_business_profile, and
    removes what the per-student Razorpay Smart Collect accounts (#661, never
    switched on) left behind: payment_online_settings.bank_transfer_enabled
    and the empty payment_collect_accounts table."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    sqlite = engine.dialect.name == "sqlite"
    if_not_exists = "" if sqlite else "IF NOT EXISTS "
    if "payment_business_profile" in tables:
        existing = {column["name"] for column in inspector.get_columns("payment_business_profile")}
        for name, ddl in (
            ("pay_details_enabled", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ("upi_id", "VARCHAR(120)"),
            ("bank_account_name", "VARCHAR(120)"),
            ("bank_account_number", "VARCHAR(40)"),
            ("bank_ifsc", "VARCHAR(11)"),
            ("bank_branch", "VARCHAR(200)"),
        ):
            if name not in existing:
                with engine.begin() as connection:
                    connection.execute(text(f"ALTER TABLE payment_business_profile ADD COLUMN {if_not_exists}{name} {ddl}"))
    if "payment_online_settings" in tables:
        existing = {column["name"] for column in inspector.get_columns("payment_online_settings")}
        if "bank_transfer_enabled" in existing:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE payment_online_settings DROP COLUMN bank_transfer_enabled"))
    if "payment_collect_accounts" in tables:
        with engine.begin() as connection:
            connection.execute(text("DROP TABLE IF EXISTS payment_collect_accounts" if sqlite else "DROP TABLE IF EXISTS payment_collect_accounts CASCADE"))


def ensure_whatsapp_log_and_billing_holds() -> None:
    """2026-12-03: the Message Log shows one row per event, automatic monthly
    drafts can be held back, and Close Out Day is gone.

    * whatsapp_messages.event_key: the event a message belongs to (its
      dedupe key without the number). Filled for older rows here.
    * payment_invoice_drafts.hold_reason: why a student's monthly draft is
      held (status HELD).
    * payment_day_closes is dropped (Close Out Day removed)."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    sqlite = engine.dialect.name == "sqlite"
    if_not_exists = "" if sqlite else "IF NOT EXISTS "
    if "whatsapp_messages" in tables:
        existing = {column["name"] for column in inspector.get_columns("whatsapp_messages")}
        if "event_key" not in existing:
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE whatsapp_messages ADD COLUMN {if_not_exists}event_key VARCHAR(200)"))
        with engine.begin() as connection:
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_whatsapp_messages_event_key ON whatsapp_messages (event_key)"))
            Rows = connection.execute(text("SELECT id, dedupe_key, to_e164 FROM whatsapp_messages WHERE event_key IS NULL")).fetchall()
            for Id, Key, Number in Rows:
                connection.execute(text("UPDATE whatsapp_messages SET event_key = :key WHERE id = :id"), {"key": MessageEventKey(Key, Number), "id": Id})
    if "payment_invoice_drafts" in tables:
        existing = {column["name"] for column in inspector.get_columns("payment_invoice_drafts")}
        if "hold_reason" not in existing:
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE payment_invoice_drafts ADD COLUMN {if_not_exists}hold_reason TEXT"))
    if "payment_day_closes" in tables:
        with engine.begin() as connection:
            connection.execute(text("DROP TABLE IF EXISTS payment_day_closes" if sqlite else "DROP TABLE IF EXISTS payment_day_closes CASCADE"))


def MessageEventKey(DedupeKey: str | None, Number: str | None) -> str:
    """'invoice:<id>:+9198...' -> 'invoice:<id>'. A key that does not end in
    the number (a Send A Test) is its own event."""
    Key = str(DedupeKey or "")
    Suffix = f":{Number}" if Number else ""
    return (Key[: -len(Suffix)] if Suffix and Key.endswith(Suffix) else Key)[:200]


def ensure_brain_smart_enabled_at_column() -> None:
    """2026-12-15 (Brain Smart, only sheets from the switch-on): when each
    switch was turned on. Switches already on get their last change time,
    which on live is the switch-on of 14 Dec night. See Alembic c3a8e1f5b9d2."""
    inspector = inspect(engine)
    if "brain_smart_settings" not in set(inspector.get_table_names()):
        return
    existing = {item["name"] for item in inspector.get_columns("brain_smart_settings")}
    with engine.begin() as connection:
        if "enabled_at" not in existing:
            connection.execute(text("ALTER TABLE brain_smart_settings ADD COLUMN enabled_at TIMESTAMP WITH TIME ZONE"))
        connection.execute(
            text("UPDATE brain_smart_settings SET enabled_at = updated_at WHERE enabled = :on AND enabled_at IS NULL"),
            {"on": True},
        )


def ensure_brain_smart_band_switches_column() -> None:
    """2026-12-17 (Brain Smart, the guide's E4): Master's MM-1 / MM-2 can be
    switched on their own. A missing value means every band follows its
    level, so nothing changes until an admin uses it. See Alembic
    e5f7b3c9d1a2."""
    inspector = inspect(engine)
    if "brain_smart_settings" not in set(inspector.get_table_names()):
        return
    existing = {item["name"] for item in inspector.get_columns("brain_smart_settings")}
    if "band_switches_json" in existing:
        return
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE brain_smart_settings ADD COLUMN band_switches_json TEXT"))
