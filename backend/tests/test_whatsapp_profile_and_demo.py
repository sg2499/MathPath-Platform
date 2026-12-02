"""2026-12-02: the WhatsApp business profile (MathPath logo, About line),
demo students' messages and numbers, real documents in test sends, and the
repeated-field check."""

import io
import json

import pytest
from fastapi import HTTPException
from PIL import Image
from pypdf import PdfReader

from app.models import PaymentInvoice, PaymentReceipt, Student
from app.models.whatsapp import WhatsAppMessage
from app.services.payments import invoices_service as inv
from app.services.payments import numbering
from app.services.payments import online_service as online
from app.services.payments import setup_service as setup
from app.services.whatsapp import admin as wa_admin
from app.services.whatsapp import outbox
from app.services.whatsapp import profile as wa_profile
from app.services.whatsapp import sample_docs
from app.services.whatsapp import templates as wa_templates
from app.services.whatsapp import webhook as wa_webhook
from tests.test_payments_phase2_invoices import _code, _req
from tests.test_payments_phase3_receipts import _pay
from tests.test_payments_phase5_online import _razorpay  # noqa: F401 -- fixture
from tests.test_whatsapp_release1 import TEST_PHONE, _wa, _world_on  # noqa: F401 -- fixture

ADDRESS = "MathPath, Laxmi Apartment, 1st Floor, Dashadrone, Checkpost, Rajarhat Main Road, Next to Urban Greens, Above Vrindavan Sweets, Kolkata 700136"


class ProfileFake:
    def __init__(self, wa):
        self.wa = wa
        self.profile = {"about": "", "address": "", "email": "", "websites": []}
        self.pictures = []
        self.updates = []

    def install(self, monkeypatch):
        monkeypatch.setattr(type(self.wa), "GetBusinessProfile", lambda _self: dict(self.profile), raising=False)
        monkeypatch.setattr(type(self.wa), "UpdateBusinessProfile", lambda _self, Fields: self._update(Fields), raising=False)
        monkeypatch.setattr(type(self.wa), "UploadProfilePicture", lambda _self, Content, FileName, MimeType: self._picture(Content, MimeType), raising=False)

    def _update(self, Fields):
        self.updates.append(Fields)
        self.profile.update({Key: Value for Key, Value in Fields.items() if Key != "profile_picture_handle"})
        if "profile_picture_handle" in Fields:
            self.profile["profile_picture_url"] = "https://pps.whatsapp.net/logo.jpg"
        return {"success": True}

    def _picture(self, Content, MimeType):
        self.pictures.append((Content, MimeType))
        return "4::picture-handle"


# --- Business profile -----------------------------------------------------------------


def test_profile_suggests_the_about_line_and_address(_wa, monkeypatch):
    db, admin = _world_on(generate=False)
    setup.UpdateBusinessProfile(db, Fields={"registeredAddress": ADDRESS}, Actor=admin)
    fake = ProfileFake(_wa)
    fake.install(monkeypatch)
    payload = wa_profile.ProfilePayload(db)
    assert payload["ready"] and payload["profile"]["pictureUrl"] is None
    about = payload["suggested"]["about"]
    assert "not read" in about and outbox.CentrePhone(outbox.GetSettings(db)) in about and len(about) <= 139
    assert payload["suggested"]["address"] == ADDRESS


def test_use_logo_uploads_a_square_picture(_wa, monkeypatch):
    db, admin = _world_on(generate=False)
    fake = ProfileFake(_wa)
    fake.install(monkeypatch)
    payload = wa_profile.UseLogo(db, Actor=admin)
    Content, MimeType = fake.pictures[0]
    picture = Image.open(io.BytesIO(Content))
    assert MimeType == "image/png" and picture.size == (640, 640)
    assert picture.convert("RGB").getpixel((5, 5)) == (255, 255, 255)  # white corners: the round crop keeps the logo
    assert fake.updates[-1] == {"profile_picture_handle": "4::picture-handle"}
    assert payload["profile"]["pictureUrl"]


def test_save_profile_checks_and_sends_the_details(_wa, monkeypatch):
    db, admin = _world_on(generate=False)
    fake = ProfileFake(_wa)
    fake.install(monkeypatch)
    for fields, code in [
        ({"about": ""}, "ABOUT_REQUIRED"),
        ({"about": "x" * 140}, "ABOUT_TOO_LONG"),
        ({"about": "Hi", "email": "nope"}, "EMAIL_INVALID"),
        ({"about": "Hi", "website": "mathpath.in"}, "WEBSITE_INVALID"),
    ]:
        with pytest.raises(HTTPException) as caught:
            wa_profile.SaveProfile(db, Fields=fields, Actor=admin)
        assert _code(caught) == code
    wa_profile.SaveProfile(db, Fields={"about": "Replies are not read.", "address": ADDRESS, "email": "bgm@example.com", "website": "https://mathpath.in"}, Actor=admin)
    assert fake.updates[-1] == {"about": "Replies are not read.", "address": ADDRESS, "email": "bgm@example.com", "vertical": "EDU", "websites": ["https://mathpath.in"]}


def test_a_reply_gets_the_do_not_reply_answer_with_the_centre_number():
    text = wa_webhook.AutoReply("+91 79809 18759")
    assert "please do not reply here" in text and "+91 79809 18759" in text and "reply STOP" in text


# --- Demo students --------------------------------------------------------------------


def test_demo_students_get_test_numbers_and_their_messages_go_to_the_test_phones(_wa):
    db, admin = _world_on(generate=False, test_mode=False)
    s1 = db.get(Student, "s1")
    s1.is_demo = True
    db.commit()
    from app.models import FeeItem

    items = db.query(FeeItem).order_by(FeeItem.name).all()
    monthly = next(item for item in items if item.billing_type == "MONTHLY")
    inv.GenerateInvoices(db, Request=_req([monthly.id], students=("s1", "s2")), IdempotencyKey="gen-demo-0001", Actor=admin)
    demo_invoice = db.query(PaymentInvoice).filter(PaymentInvoice.student_id == "s1").one()
    real_invoice = db.query(PaymentInvoice).filter(PaymentInvoice.student_id == "s2").one()
    assert demo_invoice.invoice_number == "TEST-INV-0001"
    assert real_invoice.invoice_number.startswith("MP-INV-")
    sequences = {row["key"]: row for row in numbering.ListNumberSequences(db)}
    assert set(sequences) == {"INVOICE", "RECEIPT", "EXPENSE"}  # the TEST series stay out of Document Numbering
    assert sequences["INVOICE"]["highestUsedFormatted"] == real_invoice.invoice_number

    paid = _pay(db, admin, allocations=[(demo_invoice.id, demo_invoice.amount_paise, 0)], methods=[("UPI", demo_invoice.amount_paise, "upi-demo")])
    receipt = db.get(PaymentReceipt, paid["paymentId"])
    assert receipt.receipt_number == "TEST-MRCPT-0001"
    assert numbering.ListNumberSequences(db)[1]["nextFormatted"] == "MP-MRCPT-631"  # the real receipt series is untouched

    # Test mode is off, yet the demo student's messages reach only the test phones, with the real PDF.
    demo_rows = db.query(WhatsAppMessage).filter(WhatsAppMessage.student_id == "s1").all()
    assert {row.template for row in demo_rows} >= {"invoice_issued", "payment_receipt"}
    assert all(row.test_mode and row.to_e164 in outbox.TestNumbers(outbox.GetSettings(db)) for row in demo_rows)
    assert {row.document_kind for row in demo_rows if row.template == "payment_receipt"} == {"RECEIPT"}
    real_rows = db.query(WhatsAppMessage).filter(WhatsAppMessage.student_id == "s2").all()
    assert all(not row.test_mode for row in real_rows)


# --- Real documents in test sends --------------------------------------------------------


def test_send_a_test_attaches_the_real_receipt_layout(_wa):
    db, admin = _world_on(generate=False)
    setup.UpdateBusinessProfile(db, Fields={"registeredAddress": ADDRESS}, Actor=admin)
    wa_admin.SendTest(db, TemplateName="payment_receipt", To=TEST_PHONE, Actor=admin)
    assert _wa.uploads == ["MP-MRCPT-1050.pdf"]
    content, name = sample_docs.SamplePdfFor(db, "RECEIPT", wa_templates.Get("payment_receipt").examples)
    text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)
    for expected in ["MONEY RECEIPT", "MP-MRCPT-1050", "Aarav Sharma", "MP-ST-0104", "MP-INV-0001227", "1,100.00", "UPI", "Laxmi Apartment"]:
        assert expected in text, expected


def test_the_sample_invoice_is_a_real_tax_invoice_with_the_pay_box(_wa):
    db, admin = _world_on(generate=False)
    setup.UpdateBusinessProfile(db, Fields={"upiId": "q558563023@ybl", "payDetailsEnabled": True}, Actor=admin)
    content, name = sample_docs.SamplePdfFor(db, "INVOICE", wa_templates.Get("invoice_issued").examples)
    text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)
    assert name == "MP-INV-0001227.pdf"
    for expected in ["TAX INVOICE", "MP-INV-0001227", "Aarav Sharma", "CGST", "SGST", "PAY BY UPI OR BANK TRANSFER", "q558563023@ybl"]:
        assert expected in text, expected
    assert db.query(PaymentInvoice).count() == 0  # nothing was saved


def test_meta_review_samples_use_the_real_layout(_wa):
    db, admin = _world_on(generate=False)
    for state in db.query(wa_admin.WhatsAppTemplateState).all():
        state.status = "NOT_SUBMITTED"
        state.meta_id = None
    db.commit()
    wa_admin.SubmitTemplates(db, Names=["invoice_issued"], Actor=admin)
    assert _wa.samples == ["invoice_issued-sample.pdf"]


# --- Wording checks ------------------------------------------------------------------------


def test_a_field_used_twice_is_refused_before_meta_sees_it():
    problems = wa_templates.CheckWording("Dear Parent, {{student_name}} did well. Well done {{student_name}}, keep it up.", Footer=None, ButtonText=None,
                                         Allowed=None, Examples={"student_name": "Aarav"})
    assert any("used more than once" in problem for problem in problems)
    for item in wa_templates.ALL:
        names = item.Fields()
        assert all(item.body.count("{{" + name + "}}") == 1 for name in names), item.name


def test_learning_messages_say_your_child_the_second_time():
    for name in ("practice_sheet_not_cleared", "assessment_assigned", "assessment_reattempt_assigned", "mock_below_benchmark"):
        assert "your child" in wa_templates.Get(name).body


def test_the_pay_link_shows_the_business_address(_wa):
    db, admin = _world_on()
    setup.UpdateBusinessProfile(db, Fields={"registeredAddress": ADDRESS}, Actor=admin)
    link = online.CreatePayLink(db, StudentId="s1", Actor=admin)
    page = online.PublicPayPage(db, online.ResolvePayLink(db, link["link"]["token"]), CountOpen=False)
    assert page["business"]["address"] == ADDRESS
    assert json.dumps(page)  # serialisable


def test_sender_lock_is_held_on_its_own_connection(_wa):
    """2026-12-02: the sender's lock lives on one connection from start to
    finish (checked on Postgres 16: no advisory lock left after a run, and a
    second worker can take it at once). On SQLite there is nothing to lock."""
    from app.services.whatsapp import sender

    db, admin = _world_on(generate=False)
    assert sender._Lock(db) is True
    sender._Unlock(True)
    sender._Unlock(None)
    assert sender.SendDue(db) >= 0
