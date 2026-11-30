import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./mathpath.db")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))
# httpOnly session cookies (2026-07-22 security hardening) must be Secure in
# production (HTTPS-only, both Render and Vercel are HTTPS). Local dev over
# plain http://localhost needs this off, since browsers refuse to set/send
# a Secure cookie over an insecure origin -- set COOKIE_SECURE=false in
# backend/.env for local development only, never in a deployed environment.
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() == "true"
# 2026-08-12: SEED_ON_STARTUP used to gate YLM's curriculum sync only (every
# other module's sync already ran unconditionally on every boot) -- removed
# for consistency, so YLM now matches MM/IM/PM/BM exactly. This flag has no
# remaining reads anywhere in the codebase; kept out entirely rather than
# left as a dead, misleadingly-named no-op some future .env could still set.

# SMTP / email delivery configuration for parent progress reports.
# Supports both MathPath SMTP_* variables and common EMAIL_* aliases used by deployment dashboards.
def _env_first(*Names: str, Default: str = "") -> str:
    for Name in Names:
        Value = os.getenv(Name)
        if Value is not None and str(Value).strip():
            return str(Value).strip()
    return Default

def _env_bool(*Names: str, Default: str = "false") -> bool:
    Value = _env_first(*Names, Default=Default).lower()
    return Value in {"1", "true", "yes", "on"}

SMTP_HOST = _env_first("SMTP_HOST", "EMAIL_HOST")
SMTP_PORT = int(_env_first("SMTP_PORT", "EMAIL_PORT", Default="587") or "587")
SMTP_USERNAME = _env_first("SMTP_USERNAME", "EMAIL_USERNAME", "EMAIL_HOST_USER")
SMTP_PASSWORD = _env_first("SMTP_PASSWORD", "EMAIL_PASSWORD", "EMAIL_HOST_PASSWORD").replace(" ", "")
SMTP_FROM_EMAIL = _env_first("SMTP_FROM_EMAIL", "EMAIL_FROM_EMAIL", "DEFAULT_FROM_EMAIL", Default=SMTP_USERNAME)
SMTP_FROM_NAME = _env_first("SMTP_FROM_NAME", "EMAIL_FROM_NAME", Default="MathPath Team")
SMTP_USE_TLS = _env_bool("SMTP_USE_TLS", "EMAIL_USE_TLS", Default="true")
SMTP_USE_SSL = _env_bool("SMTP_USE_SSL", "EMAIL_USE_SSL", Default="false")
SMTP_TIMEOUT_SECONDS = int(_env_first("SMTP_TIMEOUT_SECONDS", "EMAIL_TIMEOUT_SECONDS", Default="60") or "60")
# Render/Gmail can occasionally resolve smtp.gmail.com to IPv6 first on instances without IPv6 egress.
# Force IPv4 by default for production SMTP reliability.
SMTP_FORCE_IPV4 = _env_bool("SMTP_FORCE_IPV4", "EMAIL_FORCE_IPV4", Default="true")

# Optional production email API provider fallback.
# Use this when hosting provider SMTP egress is unreliable.
EMAIL_PROVIDER = _env_first("EMAIL_PROVIDER", "MAIL_PROVIDER", Default="SMTP").upper()
RESEND_API_KEY = _env_first("RESEND_API_KEY")
RESEND_FROM_EMAIL = _env_first("RESEND_FROM_EMAIL", Default=SMTP_FROM_EMAIL)
BREVO_API_KEY = _env_first("BREVO_API_KEY", "SENDINBLUE_API_KEY")
BREVO_FROM_EMAIL = _env_first("BREVO_FROM_EMAIL", Default=SMTP_FROM_EMAIL)

# Phase 8.8 active project convention.
# Keep assessment readiness bypass ON for end-to-end assessment workflow testing until the owner explicitly requests strict live gate restoration.
# A stale TEMPORARY_ASSESSMENT_READINESS_BYPASS=false environment variable must not silently override this convention.
#
# 2026-10-07 (Shailesh's decision): this is no longer a testing stopgap, it
# is the policy. Readiness is a GUIDE: it shows how much of a level's
# practice a student has finished, and the teacher decides when to assign
# the level assessment. Students who joined the platform mid-level can never
# have every sheet of that level, and "there will be scenarios in the future
# where some students are not being able to complete all the required
# sheets even if they start right from the first one, so it's better to
# keep the system flexible". Nothing about the behaviour changed on that
# date; only the words on the screens, which used to call this "testing",
# "QA", "demo verification" and "bypass". The variable names below keep
# their history. Set ASSESSMENT_READINESS_FORCE_STRICT=true only if the
# owner ever asks for the strict gate.
ASSESSMENT_READINESS_FORCE_STRICT = os.getenv("ASSESSMENT_READINESS_FORCE_STRICT", "false").lower() == "true"
TEMPORARY_ASSESSMENT_READINESS_BYPASS = not ASSESSMENT_READINESS_FORCE_STRICT

# Phase 8.8 audit metadata. This does not change behavior; it makes the active gate mode explicit to backend/frontend callers.
ASSESSMENT_READINESS_GATE_MODE = (
    "TEMPORARY_BYPASS" if TEMPORARY_ASSESSMENT_READINESS_BYPASS else "STRICT_READINESS"
)
ASSESSMENT_READINESS_GATE_LABEL = (
    "Readiness: Guide Only" if TEMPORARY_ASSESSMENT_READINESS_BYPASS else "Strict Readiness Gate Active"
)

# Controlled Admin-only assessment readiness testing override.
# Default is disabled for live safety. Enable for controlled QA/demo only.
ASSESSMENT_TESTING_OVERRIDE_ENABLED = os.getenv("ASSESSMENT_TESTING_OVERRIDE_ENABLED", "false").lower() == "true"
ASSESSMENT_TESTING_OVERRIDE_LABEL = (
    "Admin Testing Override Available" if ASSESSMENT_TESTING_OVERRIDE_ENABLED else "Admin Testing Override Disabled"
)

# Annual Competition: the screen shown before each section (2026-10-07).
# "true" (the default) lets a paper page that asks for it show the screen;
# the next section's clock does not run, and its questions are not sent,
# until the student starts the section. Set ANNUAL_SECTION_BRIEFING_ENABLED
# to "false" and restart the backend to switch the screens off for every
# paper without a deploy: sections then follow one another immediately,
# exactly as before this feature.
ANNUAL_SECTION_BRIEFING_ENABLED = os.getenv("ANNUAL_SECTION_BRIEFING_ENABLED", "true").lower() == "true"
# How long the screen counts down before it starts the section by itself.
# Sent to the paper page with every attempt payload.
ANNUAL_SECTION_BRIEFING_SECONDS = 15

# Payments Phase 5 (2026-10-09): Razorpay, the same account as the old
# platform. Set in backend/.env on the server by Shailesh; never committed.
# Test keys start rzp_test_, live keys rzp_live_. The webhook secret is the
# one typed when adding this site's own webhook in the Razorpay dashboard
# (Settings > Webhooks), separate from the old platform's webhook.
RAZORPAY_KEY_ID = _env_first("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = _env_first("RAZORPAY_KEY_SECRET")
RAZORPAY_WEBHOOK_SECRET = _env_first("RAZORPAY_WEBHOOK_SECRET")

# 2026-11-29 (WhatsApp Release 1): Meta WhatsApp Cloud API. Set by Shailesh
# in backend/.env on the server; never sent to a browser.
WHATSAPP_ACCESS_TOKEN = _env_first("WHATSAPP_ACCESS_TOKEN")
WHATSAPP_APP_SECRET = _env_first("WHATSAPP_APP_SECRET")
WHATSAPP_APP_ID = _env_first("WHATSAPP_APP_ID")
WHATSAPP_PHONE_NUMBER_ID = _env_first("WHATSAPP_PHONE_NUMBER_ID")
WHATSAPP_BUSINESS_ACCOUNT_ID = _env_first("WHATSAPP_BUSINESS_ACCOUNT_ID")
WHATSAPP_WEBHOOK_VERIFY_TOKEN = _env_first("WHATSAPP_WEBHOOK_VERIFY_TOKEN")
