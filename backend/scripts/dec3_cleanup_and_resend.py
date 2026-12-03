"""One-time, 3 Dec 2026 (Shailesh): after the WhatsApp tidy-up deploy.

  1. Delete every test message from the WhatsApp log (test phones, Send A
     Test, test students): "they are causing clutter and are garbage values".
  2. Remove December 2026's automatic monthly drafts (December was billed
     by hand) and start automatic billing from January 2027.
  3. Send December to parents (the invoices went only to the test phones,
     test mode was on): an unpaid December monthly invoice gets the invoice
     message; a paid one gets only the money receipt of the payment that paid
     it (skipped where parents already had that receipt); and the final fee
     reminder for November fees still unpaid whose reminder reached only the
     test phones.

Run with --dry-run first: it prints what it would do and changes nothing.
Everything goes through the platform's own message code (events.py), so the
outbox keys stop any message going twice.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone

from app.database import SessionLocal
from app.models import PaymentAllocation, PaymentInvoice, PaymentInvoiceDraft, PaymentReceipt, Student
from app.models.whatsapp import WhatsAppMessage
from app.services.payments.audit import WritePaymentAudit
from app.services.payments.receipts_service import InvoiceBalance
from app.services.whatsapp import events, outbox
from app.services.whatsapp.reminders import FINAL_PAY_WITHIN_DAYS
from app.services.whatsapp.sender import INDIA

PERIOD = "2026-12"


def main() -> None:
    Parser = argparse.ArgumentParser()
    Parser.add_argument("--dry-run", action="store_true")
    Args = Parser.parse_args()
    Db = SessionLocal()
    try:
        Settings_ = outbox.GetSettings(Db)
        print(f"WhatsApp enabled={Settings_.enabled} test_mode={Settings_.test_mode}")
        if not Settings_.enabled or Settings_.test_mode:
            print("STOP: WhatsApp must be on and test mode off before resending.")
            return

        # 1. Test messages.
        Tests = Db.query(WhatsAppMessage).filter(WhatsAppMessage.test_mode.is_(True)).all()
        Waiting = [Row for Row in Tests if Row.status in ("QUEUED", "SENDING")]
        print(f"1. Test messages to delete: {len(Tests)} (still waiting: {len(Waiting)})")

        # 2. December drafts.
        Drafts = Db.query(PaymentInvoiceDraft).filter(PaymentInvoiceDraft.period_key == PERIOD).all()
        ByStatus: dict[str, int] = {}
        for Row in Drafts:
            ByStatus[Row.status] = ByStatus.get(Row.status, 0) + 1
        from app.services.payments.billing_service import EnsureBillingSettings

        Billing = EnsureBillingSettings(Db)
        print(f"2. December drafts to remove: {len(Drafts)} {ByStatus}; automatic billing from {Billing.auto_from_period} -> 2027-01")

        # 3. December invoices.
        Invoices = (
            Db.query(PaymentInvoice)
            .filter(PaymentInvoice.billing_type == "MONTHLY", PaymentInvoice.period_key == PERIOD, PaymentInvoice.status != "CANCELLED")
            .order_by(PaymentInvoice.invoice_number)
            .all()
        )
        Unpaid = [Row for Row in Invoices if InvoiceBalance(Row) > 0]
        Paid = [Row for Row in Invoices if InvoiceBalance(Row) <= 0]
        Receipts: list[PaymentReceipt] = []
        for Invoice in Paid:
            for (PaymentId,) in Db.query(PaymentAllocation.payment_id).filter(PaymentAllocation.invoice_id == Invoice.id, PaymentAllocation.released_at.is_(None)).all():
                Receipt = Db.get(PaymentReceipt, PaymentId)
                if Receipt is not None and Receipt.status == "RECORDED" and Receipt not in Receipts:
                    Receipts.append(Receipt)
        AlreadySent = {
            Key for (Key,) in Db.query(WhatsAppMessage.event_key).filter(WhatsAppMessage.test_mode.is_(False), WhatsAppMessage.template == "payment_receipt").all()
        }
        ReceiptsToSend = [Row for Row in Receipts if f"receipt:{Row.id}" not in AlreadySent]
        print(f"3. December invoices: {len(Invoices)}; unpaid -> invoice message: {len(Unpaid)}; paid: {len(Paid)}")
        print(f"   receipts that paid them: {len(Receipts)}; already with parents: {len(Receipts) - len(ReceiptsToSend)}; to send now: "
              + ", ".join(Row.receipt_number for Row in ReceiptsToSend))

        # The final reminders that reached only the test phones, for fees still unpaid.
        FinalTests = Db.query(WhatsAppMessage).filter(WhatsAppMessage.test_mode.is_(True), WhatsAppMessage.template == "fee_overdue_final").all()
        Finals: dict[str, list[PaymentInvoice]] = {}
        for Row in FinalTests:
            if not Row.student_id or Row.student_id in Finals:
                continue
            Open = [
                Invoice for Invoice in Db.query(PaymentInvoice).filter(
                    PaymentInvoice.student_id == Row.student_id, PaymentInvoice.status.in_(("PENDING", "PART_PAID")),
                    PaymentInvoice.due_date.isnot(None), PaymentInvoice.period_key < PERIOD,
                ).all() if InvoiceBalance(Invoice) > 0
            ]
            if Open:
                Finals[Row.student_id] = Open
        print(f"   final reminders (November fees still unpaid): {len(Finals)} students")

        if Args.dry_run:
            print("Dry run: nothing changed.")
            return

        Deleted = Db.query(WhatsAppMessage).filter(WhatsAppMessage.test_mode.is_(True)).delete(synchronize_session=False)
        WritePaymentAudit(Db, EntityType="WHATSAPP_MESSAGE", EntityId="tests", Action="DELETE_TESTS", Actor=None, ActorName="MathPath", After={"deleted": Deleted})
        for Row in Drafts:
            Db.delete(Row)
        Billing.auto_from_period = "2027-01"
        WritePaymentAudit(Db, EntityType="BILLING", EntityId=PERIOD, Action="CLEAR_DRAFTS", Actor=None, ActorName="MathPath",
                          After={"drafts": len(Drafts), "reason": "December billed by hand; automatic from January 2027"})
        Db.commit()

        Before = Db.query(WhatsAppMessage).count()
        events.InvoicesIssued(Db, {Row.student_id: [Row.id] for Row in Unpaid})
        for Receipt in ReceiptsToSend:
            events.PaymentRecorded(Db, Receipt)
        Today = datetime.now(INDIA).date()
        for StudentId, Open in Finals.items():
            StudentRow = Db.get(Student, StudentId)
            if StudentRow is None or not StudentRow.is_active:
                continue
            First = min(Open, key=lambda Invoice: Invoice.due_date)
            Due = sum(InvoiceBalance(Invoice) for Invoice in Open)
            Late = max(1, (Today - First.due_date).days)
            outbox.Enqueue(
                Db, "fee_overdue_final", StudentRow,
                {**events._Base(StudentRow), "amount_due": events.Rupees(Due), "due_date": events.DayText(First.due_date), "days_overdue": str(Late),
                 "invoice_nos": ", ".join(Invoice.invoice_number for Invoice in sorted(Open, key=lambda Invoice: Invoice.invoice_number)[:6]),
                 "pay_by_date": events.DayText(date.fromordinal(Today.toordinal() + FINAL_PAY_WITHIN_DAYS)), "centre_phone": outbox.CentrePhone(Settings_)},
                f"resend-final:{StudentId}:{First.due_date.isoformat()}",
                ButtonStudentId=StudentRow.id,
            )
        Db.commit()
        Queued = Db.query(WhatsAppMessage).count() - Before
        print(f"Done: deleted {Deleted} test messages, removed {len(Drafts)} drafts, queued {Queued} messages to parents "
              f"at {datetime.now(timezone.utc).astimezone(INDIA):%H:%M} India time.")
    finally:
        Db.close()


if __name__ == "__main__":
    main()
