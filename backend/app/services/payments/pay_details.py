"""The business's UPI ID and bank account on unpaid invoices (2026-12-02).

Shailesh: "lets not complicate things and keep it simple ... keep options for
bank transfer or the phone pe qr that we have and the admin would see the
payment method if it is not razorpay then the admin would log in using the
buttons ... and it will get recorded accordingly and accurately."

Entered once in Payment Settings > Business Details. While switched on:

  * every unpaid invoice PDF carries a "Pay by UPI or bank transfer" box: a
    UPI QR with that invoice's balance and number filled in, the UPI ID, and
    the account name, number, IFSC and branch;
  * the student Fees page and the parent pay link show the same, with a QR
    for everything due and the student code as the payment note.

Nothing tells this site when such a payment arrives, so the office confirms
it in Collections > UPI And Bank Payments (confirm_service), which records an
ordinary receipt.
"""
from __future__ import annotations

import base64
import io
import re
from typing import Any
from urllib.parse import quote

from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import PaymentBusinessProfile
from app.services.payments.money import FormatIndianRupees, PaiseToRupeesString

UPI_ID = re.compile(r"[a-z0-9][a-z0-9._-]{1,99}@[a-z][a-z0-9.]{1,30}")
ACCOUNT_NUMBER = re.compile(r"\d{9,18}")
IFSC = re.compile(r"[A-Z]{4}0[A-Z0-9]{6}")


# ----------------------------------------------------------------------------
# Checking what the admin enters (Payment Settings > Business Details)
# ----------------------------------------------------------------------------

def CleanUpiId(Value: Any) -> str | None:
    Clean = re.sub(r"\s+", "", str(Value or "")).lower()
    if not Clean:
        return None
    if not UPI_ID.fullmatch(Clean):
        api_error(422, "UPI_ID_INVALID", "The UPI ID looks wrong. It is written like name@bank, for example mathpath@ybl.")
    return Clean


def CleanAccountNumber(Value: Any) -> str | None:
    Clean = re.sub(r"[\s-]+", "", str(Value or ""))
    if not Clean:
        return None
    if not ACCOUNT_NUMBER.fullmatch(Clean):
        api_error(422, "ACCOUNT_NUMBER_INVALID", "The account number should be 9 to 18 digits.")
    return Clean


def CleanIfsc(Value: Any) -> str | None:
    Clean = re.sub(r"\s+", "", str(Value or "")).upper()
    if not Clean:
        return None
    if not IFSC.fullmatch(Clean):
        api_error(422, "IFSC_INVALID", "The IFSC looks wrong. It has 11 characters, for example SBIN0009985.")
    return Clean


def CheckPayDetails(Profile: PaymentBusinessProfile) -> None:
    """Bank details go together, and switching on needs something to show."""
    Bank = (Profile.bank_account_name, Profile.bank_account_number, Profile.bank_ifsc)
    if any(Bank) and not all(Bank):
        api_error(422, "BANK_DETAILS_INCOMPLETE", "Enter the account name, account number and IFSC together.")
    if Profile.pay_details_enabled and not (Profile.upi_id or all(Bank)):
        api_error(422, "PAY_DETAILS_INCOMPLETE", "Add the UPI ID or the bank account before showing them on invoices.")


# ----------------------------------------------------------------------------
# What invoices and pages show
# ----------------------------------------------------------------------------

def PayDetails(db: Session) -> dict[str, Any] | None:
    """The UPI ID and bank account to print, or None while switched off."""
    Profile = db.get(PaymentBusinessProfile, "default")
    if not Profile or not Profile.pay_details_enabled:
        return None
    HasBank = bool(Profile.bank_account_name and Profile.bank_account_number and Profile.bank_ifsc)
    if not (Profile.upi_id or HasBank):
        return None
    return {
        "upiId": Profile.upi_id,
        "payeeName": Profile.bank_account_name or Profile.brand_name or Profile.legal_name,
        "accountName": Profile.bank_account_name if HasBank else None,
        "accountNumber": Profile.bank_account_number if HasBank else None,
        "ifsc": Profile.bank_ifsc if HasBank else None,
        "bankBranch": Profile.bank_branch if HasBank else None,
    }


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


def PayBox(db: Session, *, DuePaise: int, Note: str) -> dict[str, Any] | None:
    """The "Pay by UPI or bank transfer" card on the Fees page and pay link:
    the details, and a QR for everything due with ``Note`` (the student code)
    as the payment note, so the office knows whose payment it is."""
    Details = PayDetails(db)
    if not Details:
        return None
    Due = max(0, int(DuePaise or 0))
    Qr = None
    if Details["upiId"] and Due > 0:
        Qr = QrPngDataUri(UpiUri(UpiId=Details["upiId"], Payee=Details["payeeName"], AmountPaise=Due, Note=Note))
    return {**Details, "note": Note, "duePaise": Due, "dueDisplay": FormatIndianRupees(Due), "qr": Qr}


def PreviewQr(db: Session) -> str | None:
    """Payment Settings: a ₹1 QR to scan and check that it opens the right
    account. Shown whether or not the details are switched on."""
    Profile = db.get(PaymentBusinessProfile, "default")
    if not Profile or not Profile.upi_id:
        return None
    Payee = Profile.bank_account_name or Profile.brand_name or Profile.legal_name
    return QrPngDataUri(UpiUri(UpiId=Profile.upi_id, Payee=Payee, AmountPaise=100, Note="MathPath test"))
