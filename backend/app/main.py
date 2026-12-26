import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from app.database import Base, engine, SessionLocal, REQUEST_CONCURRENCY_LIMIT
from app.models import *  # noqa
from app.api.routes_health import router as health_router
from app.api.routes_auth import router as auth_router
from app.api.routes_admin import router as admin_router
from app.api.routes_admin_payments import router as admin_payments_router
from app.api.routes_admin_billing import router as admin_billing_router
from app.api.routes_public_payments import router as public_payments_router
from app.api.routes_student_fees import router as student_fees_router
from app.api.routes_student import router as student_router
from app.api.routes_teacher import router as teacher_router
from app.api.routes_teacher_reports import router as teacher_reports_router
from app.api.routes_notifications import router as notifications_router
from app.api.routes_birthdays import admin_router as admin_birthday_router, student_router as student_birthday_router, teacher_router as teacher_birthday_router
from app.api.routes_rewards import admin_router as admin_reward_router, student_router as student_reward_router
from app.api.routes_announcements import admin_router as admin_announcement_router, router as announcement_router
from app.api.routes_occasions import admin_router as admin_occasion_router
from app.api.routes_occasions import router as occasion_router
from app.api.routes_brain_smart import admin_router as admin_brain_smart_router, student_router as student_brain_smart_router, teacher_router as teacher_brain_smart_router, staff_router as staff_brain_smart_router
from app.api.routes_whatsapp import public_router as whatsapp_webhook_router, router as admin_whatsapp_router
import os
import sentry_sdk
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from app.core.rate_limit import limiter
from app.core.deploy_info import GetDeployedCommitInfo

logger = logging.getLogger("mathpath")

SENTRY_DSN = os.getenv("SENTRY_DSN")
if SENTRY_DSN:
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        traces_sample_rate=1.0,
        profiles_sample_rate=1.0,
        # 2026-09-18: tags every captured error with the exact commit that
        # produced it, so a Sentry issue answers "which deploy was this"
        # without cross-referencing timestamps against deploy history.
        release=GetDeployedCommitInfo()["commit"],
    )

app = FastAPI(title="MathPath Backend v1", version="1.0.0")

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

UPLOAD_ROOT = Path("uploads")
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_ROOT)), name="uploads")

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_URL, "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # X-New-Access-Token carries the sliding-session refresh (see
    # get_current_user() in dependencies.py) -- without explicitly exposing
    # it here, the browser's CORS policy hides ALL custom response headers
    # from frontend JS by default, so the refreshed token would be sent by
    # the server but invisible to axios and silently do nothing.
    expose_headers=["X-New-Access-Token"],
)


class RequestConcurrencyLimitMiddleware:
    """Lets at most `limit` HTTP requests be worked on at once in this
    worker; the rest wait here, holding nothing. See
    REQUEST_CONCURRENCY_LIMIT in app/database.py for the standstill this
    prevents and why the number is what it is.

    A plain ASGI wrapper (not BaseHTTPMiddleware) so it adds nothing to a
    request's path but one semaphore, and so the slot is held for the whole
    request -- including any background task that runs after the reply and
    opens a connection of its own."""

    def __init__(self, app, limit: int):
        self.app = app
        self.limit = limit
        self._semaphore = None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if self._semaphore is None:
            # Created on first use, inside the running event loop.
            import asyncio

            self._semaphore = asyncio.Semaphore(self.limit)
        async with self._semaphore:
            await self.app(scope, receive, send)


app.add_middleware(RequestConcurrencyLimitMiddleware, limit=REQUEST_CONCURRENCY_LIMIT)

# Compress replies over 1 KB (2026-10-14 speed work). The big list screens
# (readiness, Practice Control, trackers) send 1-20 MB of JSON, which
# compresses about 15x; browsers unpack it automatically.
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Apply a baseline set of security headers to every response.

    This is a JSON API backend with no server-rendered HTML pages of its own,
    so a locked-down CSP and framing policy carry no functional risk here --
    they simply close off classes of attack (clickjacking, MIME sniffing,
    cross-origin framing) that would otherwise be enabled implicitly by
    having no policy at all. setdefault() is used throughout so a route that
    already sets one of these headers deliberately (e.g. the profile-photo
    endpoint's X-Content-Type-Options) is never overridden.
    """
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    # Browsers only honor HSTS on responses actually received over HTTPS, so
    # it is safe to always set this even when running locally over HTTP.
    response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    # Let FastAPI's HTTPException handler handle normal HTTP errors.
    from fastapi import HTTPException
    if isinstance(exc, HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})
    # Log the real exception server-side (Sentry captures it too when
    # SENTRY_DSN is configured) but never leak str(exc) to the client --
    # stack traces and internal details can reveal file paths, query
    # structure, or library versions to anyone who can trigger a 500.
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"error": {"code": "INTERNAL_SERVER_ERROR", "message": "Something went wrong. Please try again.", "details": {}}})

def _StartMonthlyDraftsCheck() -> None:
    import os
    import threading
    import time

    if os.getenv("PAYMENTS_MONTHLY_DRAFTS_CHECK", "1") == "0":
        return

    def _Loop() -> None:
        time.sleep(60)
        while True:
            Session_ = SessionLocal()
            try:
                from app.services.payments.billing_service import EnsureMonthlyDrafts

                Made = EnsureMonthlyDrafts(Session_)
                if Made:
                    logger.info("Monthly billing: %s draft invoices made", Made)
            except Exception:
                Session_.rollback()
                logger.exception("Monthly billing drafts check failed")
            finally:
                Session_.close()
            from app.services.birthday_service import SecondsUntilNextCheck

            time.sleep(SecondsUntilNextCheck())

    threading.Thread(target=_Loop, name="monthly-billing-drafts", daemon=True).start()


def _StartBirthdayCheck() -> None:
    """2026-10-18 (Birthdays): every 30 minutes, make the day's birthday
    greetings and send the morning notifications (from 07:00 India time).
    Safe on several workers: each greeting is made once (unique per student
    and year) and wishes are picked under a Postgres advisory lock."""
    import os
    import threading
    import time

    if os.getenv("BIRTHDAYS_DAILY_CHECK", "1") == "0":
        return

    def _Loop() -> None:
        time.sleep(90)
        while True:
            Session_ = SessionLocal()
            try:
                from app.services.birthday_service import EnsureBirthdayGreetings

                Sent = EnsureBirthdayGreetings(Session_)
                if Sent:
                    logger.info("Birthdays: %s greetings sent", Sent)
            except Exception:
                Session_.rollback()
                logger.exception("Birthday check failed")
            finally:
                Session_.close()
            time.sleep(30 * 60)

    threading.Thread(target=_Loop, name="birthday-greetings", daemon=True).start()


def _StartCoinMilestones() -> None:
    """2026-12-09 (coins by progress): every hour, pay the steady-week runs
    and the top places of mocks that have closed. Safe on several workers:
    each milestone is paid once, checked under the student's wallet lock."""
    import os
    import threading
    import time

    if os.getenv("COIN_MILESTONES_CHECK", "1") == "0":
        return

    def _Loop() -> None:
        time.sleep(120)
        while True:
            Session_ = SessionLocal()
            try:
                from app.services.coin_rules import RunMilestones

                Paid = RunMilestones(Session_)
                if Paid.get("steady") or Paid.get("mockTop"):
                    logger.info("Coins: %s steady-week and %s mock top-place milestones paid", Paid.get("steady"), Paid.get("mockTop"))
            except Exception:
                Session_.rollback()
                logger.exception("Coin milestones check failed")
            finally:
                Session_.close()
            time.sleep(60 * 60)

    threading.Thread(target=_Loop, name="coin-milestones", daemon=True).start()


def _StartWhatsAppSender() -> None:
    """2026-11-29 (WhatsApp Release 1): every 15 seconds, send the queued
    WhatsApp messages; once a day from 10:00 India time, queue the fee
    reminders; and (2026-12-03) once a day from 21:00 India time, the
    practice sheets scheduled for today and not submitted. Does nothing until the WhatsApp keys are on the server and
    WhatsApp is switched on in Payments > WhatsApp. Safe on several workers:
    only the worker holding the Postgres advisory lock sends, and every
    reminder is queued once (unique per stage, student and due date)."""
    import os
    import threading
    import time

    if os.getenv("WHATSAPP_SENDER", "1") == "0":
        return

    def _Loop() -> None:
        from datetime import datetime

        from app.services.whatsapp import client as wa_client
        from app.services.whatsapp.learning_events import MissedSheetsTimeReached, QueueMissedSheets
        from app.services.whatsapp.reminders import QueueReminders, ReminderTimeReached
        from app.services.whatsapp.admin import SyncPendingTemplates
        from app.services.whatsapp.sender import INDIA, SendDue

        time.sleep(45)
        RemindedOn = None
        MissedSheetsOn = None
        TemplatesCheckedAt = 0.0
        RetryAt: dict[str, float] = {}

        def _Job(Name: str, Work) -> bool:
            """2026-12-03: each job on its own, so one failing (a bad record,
            Meta down) never stops the others, above all the sending. A job
            that failed waits 10 minutes before it is tried again."""
            if time.monotonic() < RetryAt.get(Name, 0.0):
                return False
            Session_ = SessionLocal()
            try:
                Work(Session_)
                RetryAt.pop(Name, None)
                return True
            except Exception:
                Session_.rollback()
                logger.exception("WhatsApp: %s failed", Name)
                if Name != "sender":
                    RetryAt[Name] = time.monotonic() + 10 * 60
                return False
            finally:
                Session_.close()

        while True:
            if wa_client.KeysReady():
                Today = datetime.now(INDIA).date()
                if RemindedOn != Today and ReminderTimeReached():
                    if _Job("fee reminders", lambda Db: logger.info("WhatsApp: %s fee reminders queued", QueueReminders(Db, Today=Today))):
                        RemindedOn = Today
                # 2026-12-03: 9 pm, today's practice sheets not submitted.
                if MissedSheetsOn != Today and MissedSheetsTimeReached():
                    if _Job("practice sheet messages", lambda Db: logger.info("WhatsApp: %s practice-not-submitted messages queued", QueueMissedSheets(Db))):
                        MissedSheetsOn = Today
                if time.monotonic() - TemplatesCheckedAt >= 30 * 60:
                    TemplatesCheckedAt = time.monotonic()
                    _Job("template check with Meta", SyncPendingTemplates)
                _Job("sender", SendDue)
            time.sleep(15)

    threading.Thread(target=_Loop, name="whatsapp-sender", daemon=True).start()


class _StartupSchemaLock:
    """2026-10-14: gunicorn starts several workers at the same moment and
    each one runs the schema steps below. Two workers creating the same
    table or adding the same column at once made one of them fail
    ("duplicate key ... pg_type_typname_nsp_index", "column ... already
    exists"), and a failed worker stops the whole backend until systemd
    restarts it -- seen in the server log on 9, 10 and 12 Oct, right after
    deploys. A Postgres advisory lock lets one worker do the schema steps
    while the others wait; when their turn comes everything already exists
    and the steps are no-ops. Other databases (SQLite in tests) skip it."""

    _KEY = 742019001  # any fixed number unique to this lock

    def __enter__(self):
        self._connection = None
        if engine.dialect.name != "postgresql":
            return self
        from sqlalchemy import text as _text

        self._connection = engine.connect()
        self._connection.execute(_text("SELECT pg_advisory_lock(:key)"), {"key": self._KEY})
        return self

    def __exit__(self, *_exc):
        if self._connection is None:
            return False
        from sqlalchemy import text as _text

        try:
            self._connection.execute(_text("SELECT pg_advisory_unlock(:key)"), {"key": self._KEY})
        finally:
            self._connection.close()
        return False


def _EnsureSchema():
    Base.metadata.create_all(bind=engine)
    # 2026-12-09: reward tiers (coins by progress). First, before anything
    # below reads reward_items through the model (the reward seed does).
    from app.services.schema_migration import ensure_reward_tier_column
    ensure_reward_tier_column()
    # ... and the coin rules row, made here (under the startup lock) so no
    # request ever has to make it; it also marks when milestones start counting.
    from app.services.coin_rules import SettingsRow
    _Db = SessionLocal()
    try:
        SettingsRow(_Db)
    finally:
        _Db.close()
    from app.services.schema_migration import ensure_student_profile_columns, ensure_teacher_columns, ensure_student_teacher_id_column, ensure_user_columns, ensure_dps_publication_columns, ensure_dps_section_marks_column, ensure_assessment_reattempt_columns, ensure_assessment_questions_lesson_id_nullable, ensure_student_level_promotions_table, ensure_assignment_attempt_chain_columns, ensure_parent_report_email_logs_table, ensure_assessment_readiness_testing_overrides_table, ensure_notifications_table, ensure_competition_mock_tables, ensure_mock_notifications_fixed, ensure_mock_gamification_tables, ensure_mock_accuracy_fixed, ensure_user_economy_columns, ensure_competition_mock_attempt_gamification_column, ensure_attempt_notification_processed_column, ensure_assessment_attempt_notification_processed_column, ensure_attempt_gamification_processed_column, ensure_assessment_attempt_gamification_processed_column, ensure_level_next_level_id_column, ensure_assignment_notified_at_column, ensure_assignments_assigned_to_id_indexed, ensure_attempt_punctuality_status_column, ensure_annual_competition_tables, ensure_annual_competition_go_live_columns, ensure_annual_competition_answer_text_column, ensure_annual_competition_practice_bank_columns, ensure_annual_competition_practice_event_decoupling
    ensure_user_columns()
    ensure_student_profile_columns()
    ensure_teacher_columns()
    ensure_student_teacher_id_column()
    ensure_user_economy_columns()
    ensure_competition_mock_attempt_gamification_column()
    ensure_attempt_notification_processed_column()
    ensure_assessment_attempt_notification_processed_column()
    ensure_attempt_gamification_processed_column()
    ensure_assessment_attempt_gamification_processed_column()
    ensure_attempt_punctuality_status_column()
    # NOTE (2026-07-11): ensure_mock_student_notifications_retroactive() and
    # recalculate_all_gamification_stats() used to run here, unconditionally,
    # on every single backend restart. They existed because mock-completion
    # side-effects (notifications, XP/coins, badges) weren't reliably firing
    # at submission time -- two other code paths in
    # competition_mock_attempt_service.py could grade an attempt without ever
    # running those hooks, so this pair of jobs tried to paper over it by
    # retroactively creating a (differently-worded, student-only, no
    # teacher/admin) notification, and by doing a full destructive wipe of
    # every student's badge/stat tables and recomputing them from scratch on
    # every deploy. That's expensive, it never covered XP/coins at all, and
    # it silently masked the real bug instead of fixing it -- and a wipe-and-
    # rebuild of every student's badges on every deploy is itself a risk if
    # evaluate_mock_exam_submission() ever regresses.
    #
    # The real fix: side-effects now run exactly once, atomically, from
    # inside SubmitCompetitionMockAttempt() itself, guarded by
    # gamification_processed_at, regardless of which path completes the
    # attempt. Historical attempts from before this fix are caught up by a
    # deliberate one-time run of backend/scripts/backfill_mock_gamification.py
    # instead of an automatic full-platform recompute on every restart.
    ensure_dps_publication_columns()
    ensure_dps_section_marks_column()
    ensure_level_next_level_id_column()
    ensure_assignment_notified_at_column()
    ensure_assignments_assigned_to_id_indexed()
    ensure_assessment_reattempt_columns()
    from app.services.schema_migration import ensure_assessment_section_marks_columns
    ensure_assessment_section_marks_columns()
    from app.services.schema_migration import ensure_assessment_paper_marks_columns
    ensure_assessment_paper_marks_columns()
    ensure_assessment_questions_lesson_id_nullable()
    ensure_student_level_promotions_table()
    ensure_assignment_attempt_chain_columns()
    ensure_parent_report_email_logs_table()
    ensure_assessment_readiness_testing_overrides_table()
    ensure_notifications_table()
    ensure_competition_mock_tables()
    ensure_mock_notifications_fixed()
    ensure_mock_gamification_tables()
    ensure_mock_accuracy_fixed()
    from app.services.schema_migration import ensure_mock_wording_updated
    ensure_mock_wording_updated()
    ensure_annual_competition_tables()
    ensure_annual_competition_go_live_columns()
    ensure_annual_competition_answer_text_column()
    ensure_annual_competition_practice_bank_columns()
    ensure_annual_competition_practice_event_decoupling()
    # 2026-10-08 (Payments Phase 1): students.centre_id, plus the default
    # centres, business details and number sequences (created once).
    from app.services.schema_migration import ensure_payments_foundation
    ensure_payments_foundation()
    # 2026-10-18 (Birthdays): the starting wish set (adds missing wishes
    # only; an admin's edits are never overwritten).
    from app.services.birthday_wishes_seed import SeedBirthdayWishes
    _Db = SessionLocal()
    try:
        SeedBirthdayWishes(_Db)
    finally:
        _Db.close()
    # 2026-10-18 (Rewards): the opening catalogue, 16 gifts with photos
    # (adds missing items only; an admin's edits are never overwritten).
    from app.services.reward_seed import SeedRewardItems
    _Db = SessionLocal()
    try:
        SeedRewardItems(_Db)
    finally:
        _Db.close()
    # 2026-11-30: WhatsApp template wording and new templates on the platform.
    from app.services.schema_migration import ensure_whatsapp_template_columns
    ensure_whatsapp_template_columns()
    # 2026-12-02: the business's UPI ID and bank account on unpaid invoices.
    from app.services.schema_migration import ensure_pay_details_columns
    ensure_pay_details_columns()
    # 2026-12-03: Message Log events, held monthly drafts, Close Out Day removed.
    from app.services.schema_migration import ensure_whatsapp_log_and_billing_holds
    ensure_whatsapp_log_and_billing_holds()
    # 2026-11-28 (several phones on one admin login): each account's existing
    # authenticator becomes its first phone, once, under the startup lock.
    from app.services.two_factor_devices import BackfillFirstDevices
    _Db = SessionLocal()
    try:
        BackfillFirstDevices(_Db)
    except Exception:  # noqa: BLE001 -- never stop the boot; it is also done on first use
        _Db.rollback()
    finally:
        _Db.close()
    # 2026-12-11 (Brain Smart): import any content version not in the database
    # yet, once, under the startup lock. Every item starts PENDING review and
    # every level starts OFF, so nothing reaches students until admin says so.
    from app.services.schema_migration import ensure_brain_smart_enabled_at_column
    ensure_brain_smart_enabled_at_column()
    from app.services.schema_migration import ensure_brain_smart_band_switches_column
    ensure_brain_smart_band_switches_column()
    from app.services.brain_smart.content import ensure_brain_smart_content
    _Db = SessionLocal()
    try:
        ensure_brain_smart_content(_Db)
    finally:
        _Db.close()
    # 2026-12-14 (Brain Smart): every activity runs two minutes, the extra
    # time all given to answering; items and students' frozen activities
    # already made are lengthened once (nothing to do on later starts).
    from app.services.brain_smart.timing import ensure_two_minute_rounds
    _Db = SessionLocal()
    try:
        ensure_two_minute_rounds(_Db)
    except Exception:  # noqa: BLE001 -- never stop the boot; new rounds are fitted on Start
        _Db.rollback()
    finally:
        _Db.close()
    # 2026-12-15 (Brain Smart): only sheets from the switch-on get an
    # activity; the ones made on 14 Dec night for older sheets, never played,
    # are removed once (nothing made after 16 Dec is ever touched).
    from app.services.brain_smart.assignments import remove_back_filled
    _Db = SessionLocal()
    try:
        _Removed = remove_back_filled(_Db)
        if _Removed:
            print(f"Brain Smart: removed {_Removed} activities for sheets done before the switch-on", flush=True)
    except Exception:  # noqa: BLE001 -- never stop the boot
        _Db.rollback()
    finally:
        _Db.close()


@app.on_event("startup")
def on_startup():
    with _StartupSchemaLock():
        _EnsureSchema()
    # 2026-10-09 (Payments revamp R3): the monthly-fee drafts on the 1st.
    # A light check every 30 minutes (and once shortly after start), safe to
    # run from every worker: the month is drafted once, under a row lock.
    _StartMonthlyDraftsCheck()
    _StartBirthdayCheck()
    _StartCoinMilestones()
    _StartWhatsAppSender()

    # Seed gamification badges safely
    from app.services.achievements import AchievementEngine
    db = SessionLocal()
    try:
        AchievementEngine.seed_badges(db)
    finally:
        db.close()
    # 2026-08-12: YLM's curriculum sync used to be gated behind SEED_ON_STARTUP
    # (opt-in only) while every other module seeded unconditionally on every
    # boot -- the one inconsistency in this list. Now matches the same
    # "always run, idempotent, additive-only" pattern as MM/IM/PM/BM below.
    # Also collapses YLM from 3 levels to 1 (YLM -> YLM-L1 -> Lessons 1-32 ->
    # DPS 1-5), removing the old YLM-L2/YLM-L3 Level rows if still present.
    # Does not create students, teachers, assignments, attempts, or demo
    # records.
    from app.seed.seed_ylm_phase1 import seed as seed_ylm_phase1
    db = SessionLocal()
    try:
        seed_ylm_phase1(db)
    finally:
        db.close()

    # Always run the Master Module curriculum sync independently from demo/legacy seed flags.
    # This is idempotent: it only creates or completes MM -> MM-L1 -> Lessons 1-30 -> DPS 1-5.
    # It does not create students, teachers, assignments, attempts, or demo records.
    from app.seed.seed_master_module import seed as seed_master_module
    db = SessionLocal()
    try:
        seed_master_module(db)
    finally:
        db.close()

    # Always run the Intermediate Module curriculum sync independently from demo/legacy
    # seed flags, mirroring the Master Module sync above. This is idempotent: it only
    # creates or completes IM -> {IM-L4, IM-L3, IM-L2} -> Lessons 1-12 -> DPS 1-5 for each
    # level. It does not create students, teachers, assignments, attempts, or demo
    # records, and shares no code with the Master Module seed
    # (app.seed.seed_intermediate_module imports only from app.question_engine.im).
    from app.seed.seed_intermediate_module import seed as seed_intermediate_module
    db = SessionLocal()
    try:
        seed_intermediate_module(db)
    finally:
        db.close()

    # Always run the Preparatory Module Level 1 curriculum sync independently from
    # demo/legacy seed flags, mirroring the Master/Intermediate Module syncs above.
    # This is idempotent: it only creates or completes PM -> PM-L1 -> Lessons 1-15 ->
    # DPS 1-5. PM-L1's first 15 lessons intentionally replicate Bridge Module's first
    # 15 lessons exactly -- see app/seed/preparatory_module_l1_config.py for why. It
    # does not create students, teachers, assignments, attempts, or demo records.
    from app.seed.seed_preparatory_module import seed as seed_preparatory_module
    db = SessionLocal()
    try:
        seed_preparatory_module(db)
    finally:
        db.close()

    # Always run the Preparatory Module Level 2 curriculum sync, mirroring
    # PM-L1's sync above -- additive only (reuses the "PM" Module row, adds
    # the "PM-L2" Level). Idempotent: only creates/completes PM -> PM-L2 ->
    # Lessons 1-12 -> DPS (5 per lesson, 6 for Lesson 8) -> normal +
    # concept-drill sections. Does not touch PM-L1's Level/Lessons/DPS at
    # all, and does not create students, teachers, assignments, attempts, or
    # demo records.
    from app.seed.seed_preparatory_module_l2 import seed as seed_preparatory_module_l2
    db = SessionLocal()
    try:
        seed_preparatory_module_l2(db)
    finally:
        db.close()

    # Always run the Preparatory Module Level 3 curriculum sync, mirroring
    # PM-L1/PM-L2's syncs above -- additive only (reuses the "PM" Module
    # row, adds the "PM-L3" Level). Idempotent: only creates/completes
    # PM -> PM-L3 -> Lessons 1-12 -> DPS 1-5 -> normal + concept-drill
    # sections. Does not touch PM-L1/PM-L2's Levels/Lessons/DPS at all,
    # and does not create students, teachers, assignments, attempts, or
    # demo records. Uses its own dedicated engine (question_engine/pm_l3)
    # with zero shared code with PM-L1/PM-L2.
    from app.seed.seed_preparatory_module_l3 import seed as seed_preparatory_module_l3
    db = SessionLocal()
    try:
        seed_preparatory_module_l3(db)
    finally:
        db.close()

    # Always run the Preparatory Module Level 4 curriculum sync -- the final
    # level of the Preparatory Module, mirroring PM-L1/L2/L3's syncs above.
    # Additive only (reuses the "PM" Module row, adds the "PM-L4" Level).
    # Idempotent: only creates/completes PM -> PM-L4 -> Lessons 1-12 -> DPS
    # 1-5 -> normal + concept-drill sections. Does not touch PM-L1/L2/L3's
    # Levels/Lessons/DPS at all, and does not create students, teachers,
    # assignments, attempts, or demo records. Uses its own dedicated engine
    # (question_engine/pm_l4) with zero shared code with any earlier level.
    from app.seed.seed_preparatory_module_l4 import seed as seed_preparatory_module_l4
    db = SessionLocal()
    try:
        seed_preparatory_module_l4(db)
    finally:
        db.close()

    # Always run the Bridge Module curriculum sync -- a distinct Module
    # (module_code "BM") sitting between PM and IM in the YLM-PM-BM-IM-MM
    # hierarchy, not another PM level. Idempotent: only creates/completes
    # BM -> BM-L1 -> Lessons 1-40 -> DPS 1-5 -> normal + concept-drill
    # sections. Does not touch any PM/IM/MM Module/Level/Lesson/DPS at all,
    # and does not create students, teachers, assignments, attempts, or
    # demo records. Uses its own dedicated engine (question_engine/bm) with
    # zero shared code with any other module or level.
    from app.seed.seed_bridge_module_l1 import seed as seed_bridge_module_l1
    db = SessionLocal()
    try:
        seed_bridge_module_l1(db)
    finally:
        db.close()

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(admin_payments_router)
app.include_router(admin_billing_router)
app.include_router(student_router)
app.include_router(student_fees_router)
app.include_router(public_payments_router)
app.include_router(teacher_router)
app.include_router(teacher_reports_router)
app.include_router(notifications_router)
app.include_router(student_birthday_router)
app.include_router(admin_birthday_router)
app.include_router(teacher_birthday_router)
app.include_router(student_reward_router)
app.include_router(admin_reward_router)
app.include_router(announcement_router)
app.include_router(admin_announcement_router)
app.include_router(occasion_router)
app.include_router(admin_occasion_router)
app.include_router(student_brain_smart_router)
app.include_router(admin_brain_smart_router)
app.include_router(teacher_brain_smart_router)
app.include_router(staff_brain_smart_router)
app.include_router(whatsapp_webhook_router)
app.include_router(admin_whatsapp_router)
