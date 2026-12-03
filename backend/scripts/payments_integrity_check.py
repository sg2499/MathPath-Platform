"""Payments check, run on the server (2026-12-03, Shailesh: "make sure no
other discrepancies as such is encountered"). Read-only.

The check lives in `app/services/payments/integrity.py`; Payments Home runs
it by itself and lists any fault under Needs Attention. It reports:
  1. invoices part-paid;
  2. money held (on no invoice and not given back: use it on dues at Record
     Payment, or give it back with Refund Held Money);
  3. invoices whose stored figures do not match their payments;
  4. receipts whose method lines do not add up;
  5. live payments on a cancelled invoice or from a cancelled receipt;
  6. more than one live monthly invoice for a student and month.

(The one-off write-off of the two old-portal advances, MP-ST-0144 ₹100 and
MP-ST-0023 ₹200, was run on 3 Dec 2026 and is no longer offered: held money
now has Refund Held Money, which keeps every receipt as it was received.)

    PYTHONPATH=. .venv/bin/python scripts/payments_integrity_check.py
"""
from __future__ import annotations

from app.database import SessionLocal
from app.services.payments.integrity import Check


def main() -> None:
    Db = SessionLocal()
    try:
        Problems = Check(Db)
        if not Problems:
            print("No discrepancies found.")
        for Title in sorted(Problems):
            print(f"{Title}: {len(Problems[Title])}")
            for Line in Problems[Title][:40]:
                print("   ", Line)
    finally:
        Db.close()


if __name__ == "__main__":
    main()
