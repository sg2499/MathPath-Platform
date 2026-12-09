"""December's monthly invoices due on the 15th (2026-12-09, Shailesh:
monthly fees are invoiced on the 1st and due on the 15th; the first reminder
goes after the 15th and the final one on the 25th).

Moves the due date of every unpaid December monthly invoice due before
15 Dec 2026 (raised 2-3 Dec, due 12-13 Dec) to 15 Dec 2026. Paid and
cancelled invoices keep their dates. The invoice PDF reads the due date from
the invoice, so it shows the new date. Each change is audited.

Read-only unless --apply.

    PYTHONPATH=. .venv/bin/python scripts/dec9_monthly_due_15th.py
    PYTHONPATH=. .venv/bin/python scripts/dec9_monthly_due_15th.py --apply
"""
from __future__ import annotations

import argparse
from datetime import date

from app.database import SessionLocal
from app.models import PaymentInvoice
from app.services.payments.audit import WritePaymentAudit

PERIOD = "2026-12"
NEW_DUE = date(2026, 12, 15)


def Move(Db, *, Apply: bool) -> list[str]:
    Rows = (
        Db.query(PaymentInvoice)
        .filter(PaymentInvoice.billing_type == "MONTHLY", PaymentInvoice.period_key == PERIOD,
                PaymentInvoice.status.in_(("PENDING", "PART_PAID")), PaymentInvoice.due_date < NEW_DUE)
        .order_by(PaymentInvoice.invoice_number)
        .all()
    )
    Lines = [f"{len(Rows)} unpaid December monthly invoices due before 15 Dec."]
    for Row in Rows:
        Lines.append(f"  {Row.invoice_number}: {Row.due_date:%d %b} -> 15 Dec")
        if Apply:
            Before = Row.due_date.isoformat()
            Row.due_date = NEW_DUE
            WritePaymentAudit(Db, EntityType="INVOICE", EntityId=Row.id, Action="DUE_DATE_CHANGED", Actor=None, ActorName="MathPath",
                              Before={"dueDate": Before}, After={"dueDate": NEW_DUE.isoformat()},
                              Reason="Monthly fees are due on the 15th (9 Dec 2026)")
    if Apply:
        Db.commit()
        Lines.append("Done.")
    else:
        Lines.append("Dry run: nothing changed. Add --apply.")
    return Lines


def main() -> None:
    Parser = argparse.ArgumentParser()
    Parser.add_argument("--apply", action="store_true")
    Args = Parser.parse_args()
    Db = SessionLocal()
    try:
        for Line in Move(Db, Apply=Args.apply):
            print(Line)
    finally:
        Db.close()


if __name__ == "__main__":
    main()
