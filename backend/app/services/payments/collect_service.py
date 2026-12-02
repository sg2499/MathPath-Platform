"""Bank transfer and UPI for fees, logged by themselves (2026-12-02).

Shailesh: "the tax invoices ... need to feed in the qr code ... with all the
necessary account details ... by any way the parent pays the payment should
get updated and logged with the payment method they used ... eliminate
manual work as much as possible."

A payment made straight into a shared bank account or a shop QR tells
nobody but the bank, so it could never be logged by itself. Instead every
student gets their own bank account number and UPI ID from Razorpay Smart
Collect. Money paid into them settles to the business's bank account, and
Razorpay sends ``virtual_account.credited`` naming the account it arrived
in, so this site knows the student at once and records the payment:

  * the method is Bank Transfer, with how it came (UPI, NEFT, IMPS or RTGS)
    and the UTR as the reference;
  * it pays the invoice whose balance is exactly the amount (the QR on each
    invoice carries that invoice's balance), else the oldest unpaid invoices
    first; anything left is the student's advance, the same rule as every
    other payment;
  * the receipt number and PDF, the WhatsApp receipt, the student's
    notification and the audit entry all follow, as for a counter payment.

Recording is idempotent on the Razorpay payment id, so a webhook delivered
twice (or two deliveries racing) makes one receipt.

What parents see: on every unpaid invoice (PDF), the Fees tab and the pay
link, a UPI QR with the amount and invoice number filled in, the student's
UPI ID, and the student's bank account for NEFT/IMPS/RTGS. Only shown while
the switch is on and the setup is complete.
"""
from __future__ import annotations

import base64
import io
import json
import logging
from typing import Any, Iterable
from urllib.parse import quote

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import api_error
from app.models import (
    OnlinePaymentEvent,
    PaymentAllocation,
    PaymentCollectAccount,
    PaymentInvoice,
    PaymentMethodLine,
    PaymentReceipt,
    Student,
    User,
)
from app.services.payments import razorpay_client as rzp
from app.services.payments.audit import WritePaymentAudit
from app.services.payments.money import FormatIndianRupees, PaiseToRupeesString

logger = logging.getLogger(__name__)

SYSTEM_ACTOR = "Razorpay (bank transfer)"
CREDIT_EVENT = "virtual_account.credited"
# Accounts made in one go from Payment Settings; the page asks again for the
# rest, so no single request runs long.
SETUP_BATCH = 25
# Accounts made on the spot for a PDF (new students between set-ups).
ON_THE_SPOT_LIMIT = 20
MODE_LABELS = {"NEFT": "NEFT", "IMPS": "IMPS", "RTGS": "RTGS", "UPI": "UPI", "IFT": "Bank transfer"}


# ----------------------------------------------------------------------------
# Switch and readiness
# ----------------------------------------------------------------------------

def _Settings(db: Session):
    from app.services.payments.online_service import GetOnlineSettingsRow

    return GetOnlineSettingsRow(db)


def BankTransferProblems(db: Session) -> list[str]:
    """What still stops bank transfer details being shown (empty = ready)."""
    from app.services.payments.online_service import _ReceiptNumberingReady

    Problems: list[str] = []
    if not rzp.KeysReady():
        Problems.append("The Razorpay keys are not set on the server.")
    if not rzp.WebhookSecretSet():
        Problems.append("The Razorpay webhook secret is not set on the server.")
    if not _ReceiptNumberingReady(db):
        Problems.append("The starting receipt number is not set.")
    return Problems


def BankTransferLive(db: Session) -> bool:
    return bool(_Settings(db).bank_transfer_enabled) and not BankTransferProblems(db)


def _Mode() -> str:
    return rzp.KeyMode() or "TEST"


# ----------------------------------------------------------------------------
# Accounts
# ----------------------------------------------------------------------------

def ActiveAccount(db: Session, StudentId: str) -> PaymentCollectAccount | None:
    return (
        db.query(PaymentCollectAccount)
        .filter(
            PaymentCollectAccount.student_id == StudentId,
            PaymentCollectAccount.key_mode == _Mode(),
            PaymentCollectAccount.status == "ACTIVE",
        )
        .first()
    )


def _Receiver(Entity: dict[str, Any], Kind: str) -> dict[str, Any]:
    for Receiver in Entity.get("receivers") or []:
        if isinstance(Receiver, dict) and Receiver.get("entity") == Kind:
            return Receiver
    return {}


def _Clip(Value: Any, Limit: int) -> str | None:
    Text = str(Value or "").strip()
    return Text[:Limit] or None


def EnsureAccount(db: Session, StudentRow: Student) -> PaymentCollectAccount:
    """The student's account, made at Razorpay the first time. Commits.

    The student row is locked while Razorpay is asked, so two requests for
    the same student can never make two accounts."""
    from app.services.payments.receipts_service import _LockStudent

    Existing = ActiveAccount(db, StudentRow.id)
    if Existing:
        return Existing
    _LockStudent(db, StudentRow.id)
    Existing = ActiveAccount(db, StudentRow.id)
    if Existing:
        db.commit()
        return Existing
    UserRow = db.get(User, StudentRow.user_id)
    Name = UserRow.full_name if UserRow else StudentRow.student_code
    try:
        Entity = rzp.GetRazorpayClient().CreateVirtualAccount(
            Description=f"MathPath fees: {Name} ({StudentRow.student_code})",
            Notes={"studentId": StudentRow.id, "studentCode": StudentRow.student_code},
        )
    except rzp.RazorpayError:
        db.rollback()
        raise
    Bank = _Receiver(Entity, "bank_account")
    Upi = _Receiver(Entity, "vpa")
    Row = PaymentCollectAccount(
        student_id=StudentRow.id,
        key_mode=_Mode(),
        razorpay_va_id=str(Entity.get("id") or ""),
        account_name=_Clip(Bank.get("name") or Entity.get("name"), 120),
        account_number=_Clip(Bank.get("account_number"), 40),
        ifsc=_Clip(Bank.get("ifsc"), 20),
        bank_name=_Clip(Bank.get("bank_name"), 120),
        upi_id=_Clip(Upi.get("address"), 120),
        status="ACTIVE",
    )
    if not Row.razorpay_va_id or not (Row.account_number or Row.upi_id):
        db.rollback()
        raise rzp.RazorpayError("Razorpay did not return the account details.", Code="BAD_RESPONSE")
    db.add(Row)
    WritePaymentAudit(db, EntityType="COLLECT_ACCOUNT", EntityId=Row.razorpay_va_id, Action="CREATE", Actor=None, ActorName=SYSTEM_ACTOR,
                      After={"student": StudentRow.student_code, "accountNumber": Row.account_number, "ifsc": Row.ifsc, "upiId": Row.upi_id, "keyMode": Row.key_mode})
    db.commit()
    return Row


def _SiblingSession(db: Session) -> Session:
    """A session of its own on the same database, so making accounts never
    commits (or rolls back) the caller's work."""
    return sessionmaker(bind=db.get_bind(), autoflush=False, autocommit=False, future=True)()


def EnsureAccountsQuietly(db: Session, StudentIds: Iterable[str], *, Limit: int = ON_THE_SPOT_LIMIT) -> None:
    """Makes the missing accounts for these students, at most Limit, in a
    separate session. A failure is logged and skipped: the PDF or page is
    simply shown without the box this time."""
    Wanted = [Id for Id in dict.fromkeys(StudentIds) if Id]
    if not Wanted:
        return
    Have = {
        Row.student_id
        for Row in db.query(PaymentCollectAccount.student_id).filter(
            PaymentCollectAccount.student_id.in_(Wanted), PaymentCollectAccount.key_mode == _Mode(), PaymentCollectAccount.status == "ACTIVE"
        )
    }
    Missing = [Id for Id in Wanted if Id not in Have][:Limit]
    if not Missing:
        return
    Side = _SiblingSession(db)
    try:
        for StudentId in Missing:
            StudentRow = Side.get(Student, StudentId)
            if not StudentRow:
                continue
            try:
                EnsureAccount(Side, StudentRow)
            except Exception as Error:  # noqa: BLE001 -- never stop a PDF or page
                Side.rollback()
                logger.warning("Bank transfer account for %s not made: %s", StudentId, Error)
    finally:
        Side.close()


def SetUpMissingAccounts(db: Session, *, Actor: User | None) -> dict[str, Any]:
    """Payment Settings > Set Up Accounts: makes the next batch of missing
    accounts for active students. The page calls again while some remain."""
    if not rzp.KeysReady():
        api_error(409, "KEYS_MISSING", "The Razorpay keys are not set on the server.")
    Students = (
        db.query(Student)
        .filter(Student.is_active == True, Student.is_demo == False)  # noqa: E712
        .order_by(Student.student_code.asc())
        .all()
    )
    Have = {
        Row.student_id
        for Row in db.query(PaymentCollectAccount.student_id).filter(PaymentCollectAccount.key_mode == _Mode(), PaymentCollectAccount.status == "ACTIVE")
    }
    Missing = [Row for Row in Students if Row.id not in Have]
    Created = 0
    Failed: list[dict[str, str]] = []
    for StudentRow in Missing[:SETUP_BATCH]:
        try:
            EnsureAccount(db, StudentRow)
            Created += 1
        except rzp.RazorpayError as Error:
            db.rollback()
            Failed.append({"studentCode": StudentRow.student_code, "error": str(Error)})
            if Error.code in ("KEYS_MISSING", "UNREACHABLE") or (Error.status or 0) in (401, 403):
                break  # the same answer for every student: stop and say so
    if Created or Failed:
        WritePaymentAudit(db, EntityType="COLLECT_ACCOUNT", EntityId="setup", Action="SETUP", Actor=Actor,
                          After={"created": Created, "failed": len(Failed), "keyMode": _Mode()})
        db.commit()
    Remaining = max(0, len(Missing) - Created)
    return {"created": Created, "failed": Failed, "remaining": Remaining, "status": BankTransferStatus(db)}


def AccountPayload(Row: PaymentCollectAccount | None) -> dict[str, Any] | None:
    if not Row:
        return None
    return {
        "accountName": Row.account_name,
        "accountNumber": Row.account_number,
        "ifsc": Row.ifsc,
        "bankName": Row.bank_name,
        "upiId": Row.upi_id,
        "keyMode": Row.key_mode,
    }


# ----------------------------------------------------------------------------
# QR
# ----------------------------------------------------------------------------

def UpiUri(*, UpiId: str, Payee: str | None, AmountPaise: int | None, Note: str | None) -> str:
    """The standard UPI payment link every UPI app reads from a QR."""
    Parts = [f"pa={quote(UpiId, safe='@.-_')}"]
    if Payee:
        Parts.append(f"pn={quote(Payee[:50])}")
    if AmountPaise and AmountPaise > 0:
        Parts.append(f"am={PaiseToRupeesString(AmountPaise)}")
    Parts.append("cu=INR")
    if Note:
        Parts.append(f"tn={quote(Note[:50])}")
    return "upi://pay?" + "&".join(Parts)


def QrPngDataUri(Text: str) -> str:
    import qrcode

    Code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    Code.add_data(Text)
    Code.make(fit=True)
    Buffer = io.BytesIO()
    Code.make_image(fill_color="black", back_color="white").save(Buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(Buffer.getvalue()).decode("ascii")


# ----------------------------------------------------------------------------
# What invoices and pages show
# ----------------------------------------------------------------------------

def PayDetailsForInvoices(db: Session, Invoices: Iterable[PaymentInvoice], *, Create: bool = True) -> dict[str, dict[str, Any]]:
    """{student_id: account details} for the invoice PDF's payment box. Empty
    while the switch is off or the setup is incomplete. Makes missing
    accounts on the spot (in a separate session) for unpaid invoices."""
    from app.services.payments.receipts_service import InvoiceBalance

    Rows = list(Invoices)
    if not Rows or not BankTransferLive(db):
        return {}
    Unpaid = [Row.student_id for Row in Rows if Row.status in ("PENDING", "PART_PAID") and InvoiceBalance(Row) > 0]
    if not Unpaid:
        return {}
    if Create:
        EnsureAccountsQuietly(db, Unpaid)
    Accounts = (
        db.query(PaymentCollectAccount)
        .filter(PaymentCollectAccount.student_id.in_(set(Unpaid)), PaymentCollectAccount.key_mode == _Mode(), PaymentCollectAccount.status == "ACTIVE")
        .all()
    )
    return {Row.student_id: AccountPayload(Row) for Row in Accounts}


def StudentPayBox(db: Session, StudentRow: Student, *, DuePaise: int, Note: str | None = None) -> dict[str, Any] | None:
    """The "Pay by UPI or bank transfer" card on the Fees tab and pay link:
    the student's account, and a QR for everything due."""
    if not BankTransferLive(db):
        return None
    Row = ActiveAccount(db, StudentRow.id)
    if not Row:
        EnsureAccountsQuietly(db, [StudentRow.id], Limit=1)
        Row = ActiveAccount(db, StudentRow.id)
    if not Row:
        return None
    Payload = AccountPayload(Row) or {}
    Payload["duePaise"] = max(0, int(DuePaise or 0))
    Payload["dueDisplay"] = FormatIndianRupees(Payload["duePaise"])
    Payload["qr"] = None
    if Row.upi_id and Payload["duePaise"] > 0:
        Payload["qr"] = QrPngDataUri(UpiUri(UpiId=Row.upi_id, Payee=Row.account_name, AmountPaise=Payload["duePaise"], Note=Note or f"MathPath {StudentRow.student_code}"))
    return Payload


def BankTransferStatus(db: Session) -> dict[str, Any]:
    """Payment Settings: the switch, what is missing, and how far set-up is."""
    Row = _Settings(db)
    Problems = BankTransferProblems(db)
    Active = db.query(Student.id).filter(Student.is_active == True, Student.is_demo == False).count()  # noqa: E712
    Ready = (
        db.query(PaymentCollectAccount.id)
        .join(Student, Student.id == PaymentCollectAccount.student_id)
        .filter(PaymentCollectAccount.key_mode == _Mode(), PaymentCollectAccount.status == "ACTIVE",
                Student.is_active == True, Student.is_demo == False)  # noqa: E712
        .count()
    )
    Unmatched = (
        db.query(OnlinePaymentEvent)
        .filter(OnlinePaymentEvent.event_type == "TRANSFER_UNMATCHED")
        .order_by(OnlinePaymentEvent.created_at.desc())
        .limit(10)
        .all()
    )
    Recorded = db.query(OnlinePaymentEvent.id).filter(OnlinePaymentEvent.event_type == "TRANSFER_RECORDED").count()
    return {
        "enabled": bool(Row.bank_transfer_enabled),
        "live": bool(Row.bank_transfer_enabled) and not Problems,
        "problems": Problems,
        "keyMode": rzp.KeyMode(),
        "activeStudents": Active,
        "accountsReady": Ready,
        "accountsMissing": max(0, Active - Ready),
        "recordedCount": Recorded,
        "unmatched": [
            {"createdAt": Item.created_at.isoformat() if Item.created_at else None, "detail": Item.detail, "razorpayPaymentId": Item.razorpay_payment_id}
            for Item in Unmatched
        ],
    }


def SetBankTransferEnabled(db: Session, *, Enabled: bool, Actor: User | None) -> None:
    """Never commits; UpdateOnlineSettings does."""
    Row = _Settings(db)
    if Enabled and not Row.bank_transfer_enabled:
        Problems = BankTransferProblems(db)
        if Problems:
            api_error(409, "BANK_TRANSFER_NOT_READY", "Bank transfer cannot be switched on yet. " + " ".join(Problems))
    Row.bank_transfer_enabled = bool(Enabled)


# ----------------------------------------------------------------------------
# Recording a payment Razorpay tells us about
# ----------------------------------------------------------------------------

def _Transfer(Payload: dict[str, Any]) -> tuple[str, str | None, str | None]:
    """(mode, UTR, payer bank) from the bank_transfer or upi_transfer part."""
    Bank = ((Payload.get("bank_transfer") or {}).get("entity")) or {}
    if Bank:
        Payer = Bank.get("payer_bank_account") or {}
        return str(Bank.get("mode") or "NEFT").upper(), _Clip(Bank.get("bank_reference"), 60), _Clip(Payer.get("bank_name"), 80)
    Upi = ((Payload.get("upi_transfer") or {}).get("entity")) or {}
    return "UPI", _Clip(Upi.get("rrn"), 60), _Clip(Upi.get("payer_bank"), 80)


def _Allocate(db: Session, *, Receipt: PaymentReceipt, StudentId: str, Amount: int) -> int:
    """Pays the student's unpaid invoices from this receipt, as direct
    payments (so the receipt lists them, exactly like a counter payment):
    the invoice whose balance is exactly this amount first (the QR on each
    invoice carries its own balance), else the oldest first. Returns what is
    left over, which stays as the student's advance."""
    from app.services.payments.online_service import _UnpaidInvoices
    from app.services.payments.receipts_service import InvoiceBalance, RecomputeInvoice

    Unpaid = _UnpaidInvoices(db, StudentId, Lock=True)
    for Invoice in Unpaid:
        RecomputeInvoice(db, Invoice)
    Exact = next((Invoice for Invoice in Unpaid if InvoiceBalance(Invoice) == Amount), None)
    Order = [Exact] if Exact else Unpaid
    Left = Amount
    for Invoice in Order:
        Take = min(InvoiceBalance(Invoice), Left)
        if Take <= 0:
            continue
        db.add(PaymentAllocation(payment_id=Receipt.id, invoice_id=Invoice.id, amount_paise=Take, discount_paise=0, kind="DIRECT"))
        db.flush()
        RecomputeInvoice(db, Invoice)
        Left -= Take
        if Left <= 0:
            break
    return Left


def RecordCredit(db: Session, *, Payload: dict[str, Any], EventId: str | None, Source: str = "WEBHOOK") -> tuple[int, dict[str, Any]]:
    """virtual_account.credited -> a Bank Transfer receipt. Returns (HTTP
    status, body) for the webhook: 503 asks Razorpay to send it again."""
    from app.services.payments.numbering import TakeNextNumber
    from app.services.payments.online_service import (
        NotifyPaymentReceived,
        _AddEvent,
        _PaymentDate,
        _ReceiptForPayment,
        _ReceiptNumberingReady,
        _SafeEntity,
    )
    from app.services.payments.receipts_service import _AuditShape, _LockStudent, _Snapshot

    Entity = ((Payload.get("payment") or {}).get("entity")) or {}
    Account = ((Payload.get("virtual_account") or {}).get("entity")) or {}
    PaymentId = _Clip(Entity.get("id"), 40)
    VaId = _Clip(Account.get("id"), 40)
    Amount = int(Entity.get("amount") or 0)
    if not PaymentId:
        return 200, {"status": "ignored"}

    Row = db.query(PaymentCollectAccount).filter(PaymentCollectAccount.razorpay_va_id == (VaId or "")).first()
    if not Row:
        # Paid into an account this site did not make (or a test account).
        _AddEvent(db, Order=None, Source=Source, Type="TRANSFER_UNMATCHED", PaymentId=PaymentId, EventId=EventId,
                  Detail=f"{FormatIndianRupees(Amount)} arrived in Razorpay account {VaId or '?'}, which is not a student's account here. Check it in Razorpay.",
                  Payload=_SafeEntity(Entity))
        db.commit()
        return 200, {"status": "unmatched"}

    StudentRow = _LockStudent(db, Row.student_id)
    Existing = _ReceiptForPayment(db, PaymentId)
    if Existing:
        db.commit()
        return 200, {"status": "duplicate", "receiptNumber": Existing.receipt_number}

    Problem = None
    if str(Entity.get("status") or "captured") != "captured":
        Problem = f"Razorpay status is {Entity.get('status')}, not captured."
    elif str(Entity.get("currency") or "INR") != "INR" or Amount <= 0:
        Problem = "The payment amount from Razorpay is not valid."
    elif not _ReceiptNumberingReady(db):
        Problem = "The starting receipt number is not set, so the receipt could not be made."
    if Problem:
        _AddEvent(db, Order=None, Source=Source, Type="TRANSFER_NOT_RECORDED", PaymentId=PaymentId, Detail=f"{StudentRow.student_code}: {Problem}", Payload=_SafeEntity(Entity))
        db.commit()
        return 503, {"status": "pending", "reason": Problem}

    Mode, Utr, PayerBank = _Transfer(Payload)
    ModeLabel = MODE_LABELS.get(Mode, Mode.title())
    Reference = " ".join(Part for Part in (ModeLabel, Utr or PaymentId) if Part)[:120]
    Receipt = PaymentReceipt(
        receipt_number=TakeNextNumber(db, "RECEIPT"),
        student_id=StudentRow.id,
        payment_date=_PaymentDate(Entity),
        pay_by=None,
        received_by_user_id=None,
        received_by_name="Bank transfer (automatic)",
        amount_paise=Amount,
        discount_paise=0,
        discount_reason=None,
        note=(f"Paid by {ModeLabel}" + (f" from {PayerBank}" if PayerBank else "") + " into the student's own account; recorded automatically"
              + (". Razorpay test mode: no real money moved" if Row.key_mode == "TEST" else "")),
        channel="ONLINE",
        status="RECORDED",
        centre_id=StudentRow.centre_id,
        snapshot_json=json.dumps(_Snapshot(db, StudentRow), sort_keys=True),
        idempotency_key=f"rzp-{PaymentId}",
        source="BANK_TRANSFER",
        created_by_user_id=None,
    )
    try:
        db.add(Receipt)
        db.flush()
    except IntegrityError:
        db.rollback()  # the same payment, recorded by a parallel delivery
        return 200, {"status": "duplicate"}
    db.add(PaymentMethodLine(payment_id=Receipt.id, method="BANK_TRANSFER", amount_paise=Amount, reference=Reference, line_order=0))
    db.flush()
    _Allocate(db, Receipt=Receipt, StudentId=StudentRow.id, Amount=Amount)
    _AddEvent(db, Order=None, Source=Source, Type="TRANSFER_RECORDED", PaymentId=PaymentId, EventId=EventId,
              Detail=f"Receipt {Receipt.receipt_number}, {FormatIndianRupees(Amount)} by {ModeLabel} for {StudentRow.student_code}",
              Payload=_SafeEntity(Entity))
    WritePaymentAudit(db, EntityType="PAYMENT", EntityId=Receipt.id, Action="CREATE", Actor=None, ActorName=SYSTEM_ACTOR,
                      After={**_AuditShape(db, Receipt), "channel": "ONLINE", "method": "BANK_TRANSFER", "razorpayPaymentId": PaymentId, "virtualAccountId": Row.razorpay_va_id})
    NotifyPaymentReceived(db, Receipt)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return 200, {"status": "duplicate"}
    return 200, {"status": "ok", "receiptNumber": Receipt.receipt_number}


def HandleCreditWebhook(db: Session, *, Data: dict[str, Any], EventId: str | None) -> tuple[int, dict[str, Any]]:
    """Called by the Razorpay webhook after its signature has been checked."""
    if EventId and db.query(OnlinePaymentEvent.id).filter(OnlinePaymentEvent.razorpay_event_id == EventId).first():
        return 200, {"status": "duplicate"}
    return RecordCredit(db, Payload=Data.get("payload") or {}, EventId=EventId)
