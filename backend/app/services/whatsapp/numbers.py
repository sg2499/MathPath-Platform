"""Parent WhatsApp numbers (2026-11-29, WhatsApp Release 1).

A student has two parent slots, FATHER and MOTHER. Each slot's number is
taken from `*_whatsapp`, or from `*_mobile` when the WhatsApp field is
empty. It is read into international form ("+919812345678"). Indian
numbers are usually typed without +91; a number that can't be read
confidently is kept with an empty `e164` and shown on Numbers To Fix,
never guessed.

`SyncStudentNumbers` keeps the `whatsapp_numbers` rows in step with the
student record. It runs whenever a student's numbers are read (sending,
the admin pages), so no student-edit route needs a hook. When a number
changes, the parent's consent and the on-WhatsApp status start over,
because they belonged to the old number.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.models import Student
from app.models.whatsapp import WhatsAppNumber

SLOTS = ("FATHER", "MOTHER")


def Normalise(Raw: str | None) -> str | None:
    """"98123 45678" -> "+919812345678"; None when it can't be read."""
    if not Raw:
        return None
    Text = str(Raw).strip()
    Plus = Text.startswith("+") or Text.startswith("00")
    Digits = re.sub(r"\D", "", Text)
    if Text.startswith("00"):
        Digits = Digits[2:]
    if not Digits:
        return None
    if Plus:
        # Written with its country code already: keep it when the length is plausible.
        if Digits.startswith("91"):
            return "+" + Digits if len(Digits) == 12 and Digits[2] in "6789" else None
        return "+" + Digits if 8 <= len(Digits) <= 15 else None
    if len(Digits) == 10 and Digits[0] in "6789":
        return "+91" + Digits
    if len(Digits) == 11 and Digits.startswith("0") and Digits[1] in "6789":
        return "+91" + Digits[1:]
    if len(Digits) == 12 and Digits.startswith("91") and Digits[2] in "6789":
        return "+" + Digits
    # Anything else (a foreign number typed without its +code, a short
    # number) is left for a person to fix.
    return None


def _SlotRaw(StudentRow: Student, Slot: str) -> str | None:
    if Slot == "FATHER":
        return (StudentRow.father_whatsapp or "").strip() or (StudentRow.father_mobile or "").strip() or None
    return (StudentRow.mother_whatsapp or "").strip() or (StudentRow.mother_mobile or "").strip() or None


def SyncStudentNumbers(Db: Session, StudentRow: Student) -> list[WhatsAppNumber]:
    Rows = {Row.slot: Row for Row in Db.query(WhatsAppNumber).filter(WhatsAppNumber.student_id == StudentRow.id).all()}
    Result: list[WhatsAppNumber] = []
    for Slot in SLOTS:
        Raw = _SlotRaw(StudentRow, Slot)
        E164 = Normalise(Raw)
        Row = Rows.get(Slot)
        if Row is None:
            if not Raw:
                continue
            Row = WhatsAppNumber(student_id=StudentRow.id, slot=Slot, raw=Raw, e164=E164)
            Db.add(Row)
        elif (Row.raw or "") != (Raw or "") or (Row.e164 or None) != E164:
            # The number on the student record changed: it is a new number.
            Row.raw = Raw
            Row.e164 = E164
            Row.consent = False
            Row.consent_at = None
            Row.consent_by_user_id = None
            Row.on_whatsapp = "UNKNOWN"
            Row.last_error = None
            Row.stopped = False
            Row.stopped_at = None
            Row.stopped_reason = None
        Result.append(Row)
    Db.flush()
    return [Row for Row in Result if Row.raw]


def SendableNumbers(Db: Session, StudentRow: Student) -> list[str]:
    """The distinct numbers a message for this student goes to: readable,
    consented, not stopped, not known to be off WhatsApp."""
    Seen: list[str] = []
    for Row in SyncStudentNumbers(Db, StudentRow):
        if not Row.e164 or not Row.consent or Row.stopped or Row.on_whatsapp == "NO":
            continue
        if Row.e164 not in Seen:
            Seen.append(Row.e164)
    return Seen


def MarkConsent(Db: Session, Row: WhatsAppNumber, Consent: bool, UserId: str | None) -> None:
    Row.consent = bool(Consent)
    Row.consent_at = datetime.now(timezone.utc) if Consent else None
    Row.consent_by_user_id = UserId if Consent else None


def MarkStopped(Db: Session, E164: str, Reason: str) -> int:
    """A parent replied STOP (or staff stopped the number): every slot
    holding that number stops receiving messages."""
    Now = datetime.now(timezone.utc)
    Count = 0
    for Row in Db.query(WhatsAppNumber).filter(WhatsAppNumber.e164 == E164, WhatsAppNumber.stopped.is_(False)).all():
        Row.stopped = True
        Row.stopped_at = Now
        Row.stopped_reason = Reason[:120]
        Count += 1
    return Count
