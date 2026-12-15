"""Promotion: the new level's book invoice and one WhatsApp to the parents
(Shailesh, 15 Dec 2026)."""

import json

from app.models import FeeItem, Student
from app.models.models import Level, StudentLevelPromotion
from app.models.payments import BookInvoiceTask
from app.models.whatsapp import WhatsAppTemplateState
from app.services.payments import book_invoices as books
from app.services.payments import invoices_service as inv
from app.services.payments import setup_service as setup
from app.services.whatsapp import admin as wa_admin
from app.services.whatsapp import learning_events as learn
from app.services.whatsapp import outbox, sender, webhook
from app.services.whatsapp import templates as wa_templates
from tests.test_payments_phase5_online import _razorpay  # noqa: F401 -- autouse: Razorpay faked
from tests.test_whatsapp_learning_messages import SUBMITTED, _assessment, _params
from tests.test_whatsapp_release1 import TEST_PHONE, _messages, _signed, _wa, _world_on  # noqa: F401 -- autouse fixture


def _ready(*, combined=True, book=True):
    db, admin = _world_on(generate=False)
    db.add(Level(id="lvl-im4", module_id="mod-im", level_code="IM-L4", level_name="Intermediate Level 4"))
    db.flush()
    db.get(Level, "lvl-im3").next_level_id = "lvl-im4"
    db.commit()
    if book:
        item = db.get(FeeItem, setup.CreateFeeItem(db, Name="Intermediate Level 4 Content Charges", Amount="650", BillingType="ONE_TIME", Actor=admin)["feeItemId"])
        item.article_kind, item.level_code, item.is_stock = "BOOK", "IM-L4", False
        db.commit()
    if not combined:
        row = outbox.GetSettings(db)
        switches = json.loads(row.template_switches_json)
        switches["level_promoted_invoice"] = False
        row.template_switches_json = json.dumps(switches)
        db.commit()
    return db, admin


def _promote(db, admin, sid="s1"):
    """What PromoteAssessmentStudentToNextLevel does once the promotion is saved."""
    promotion = StudentLevelPromotion(student_id=sid, student_code=f"MP-{sid.upper()}", from_level_id="lvl-im3", from_level_code="IM-L3",
                                      to_level_id="lvl-im4", to_level_code="IM-L4", promoted_at=SUBMITTED, status="PROMOTED",
                                      assessment_assignment_id=_assessment(db).id)
    db.add(promotion)
    db.commit()
    invoice = books.OnPromoted(db, promotion, admin)
    learn.LevelPromoted(db, promotion, invoice)
    db.commit()
    return promotion, invoice


def test_one_message_with_the_promotion_and_the_book_invoice():
    db, admin = _ready()
    promotion, invoice = _promote(db, admin)
    assert invoice is not None and invoice.fee_name == "Intermediate Level 4 Content Charges" and invoice.amount_paise == 65000
    assert db.query(BookInvoiceTask).one().status == "ISSUED"
    rows = _messages(db, "level_promoted_invoice")
    assert rows and _messages(db, "level_promoted") == [] and _messages(db, "invoice_issued") == []
    row = rows[0]
    params = _params(row)
    assert (params["old_level"], params["new_level"], params["invoice_no"], params["amount"]) == ("Intermediate Level 3", "Intermediate Level 4", invoice.invoice_number, "650.00")
    assert params["invoice_items"] and params["due_date"]
    assert (row.document_kind, row.document_ref_id, row.button_student_id) == ("INVOICE", invoice.id, "s1")
    assert row.event_key == f"level_promoted:{promotion.id}"
    # A repeat of the same promotion queues nothing more.
    learn.LevelPromoted(db, promotion, invoice)
    db.commit()
    assert len(_messages(db, "level_promoted_invoice")) == len(rows)


def test_until_meta_approves_it_the_two_messages_go_one_after_the_other():
    db, admin = _ready(combined=False)
    _, invoice = _promote(db, admin)
    assert _messages(db, "level_promoted_invoice") == []
    assert _messages(db, "level_promoted") and [row.document_ref_id for row in _messages(db, "invoice_issued")][0] == invoice.id


def test_no_book_for_the_level_sends_the_promotion_alone():
    db, admin = _ready(book=False)
    _, invoice = _promote(db, admin)
    assert invoice is None and db.query(BookInvoiceTask).one().status == "NO_BOOK"
    assert _messages(db, "level_promoted") and _messages(db, "level_promoted_invoice") == [] and _messages(db, "invoice_issued") == []


def test_an_invoice_cancelled_or_paid_during_the_hold_still_tells_the_parent_about_the_promotion():
    db, admin = _ready()
    _, invoice = _promote(db, admin)
    row = _messages(db, "level_promoted_invoice")[0]
    inv.CancelInvoice(db, InvoiceId=invoice.id, Reason="Wrong book", Actor=admin)
    assert sender.StillWanted(db, row) is True
    assert (row.template, row.document_kind, row.document_ref_id, row.button_student_id) == ("level_promoted", None, None, None)


def test_a_demo_student_gets_it_on_the_test_phones_only_and_the_open_access_account_never():
    db, admin = _ready()
    db.get(Student, "s1").is_demo = True
    db.commit()
    _, invoice = _promote(db, admin)
    rows = _messages(db, "level_promoted_invoice")
    assert invoice is not None and [row.to_e164 for row in rows] == [TEST_PHONE] and rows[0].test_mode is True
    # Everything else for a demo student still goes nowhere (2026-12-09).
    assert outbox.Enqueue(db, "level_promoted", db.get(Student, "s1"), {"x": "y"}, "other:1") == []
    db2, admin2 = _ready()
    db2.get(Student, "s1").student_code = "MP-ST-001"
    db2.commit()
    _, none = _promote(db2, admin2)
    assert none is None and _messages(db2) == [] and db2.query(BookInvoiceTask).count() == 0


def test_the_combined_message_switches_itself_on_once_meta_approves_it():
    db, admin = _ready()
    row = outbox.GetSettings(db)
    switches = json.loads(row.template_switches_json)
    switches.pop("level_promoted_invoice")
    row.template_switches_json = json.dumps(switches)
    db.merge(WhatsAppTemplateState(name="level_promoted_invoice", status="PENDING", category="UTILITY"))
    db.commit()
    assert not outbox.Usable(db, "level_promoted_invoice")
    body = json.dumps({"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "message_template_status_update",
                       "value": {"event": "APPROVED", "message_template_name": "level_promoted_invoice", "message_template_id": "99"}}]}]}).encode()
    assert webhook.HandleEvent(db, body, _signed(body))[0] == 200
    assert outbox.Usable(db, "level_promoted_invoice")
    # An admin's own choice is kept: switched off stays off.
    wa_admin.UpdateSettings(db, Fields={"templateSwitches": {"level_promoted_invoice": False}}, Actor=admin)
    assert wa_admin.AutoSwitchOn(db) == [] and not outbox.Usable(db, "level_promoted_invoice")


def test_the_new_template_is_valid_for_meta():
    assert wa_templates.CheckDefinitions() == []
    template = wa_templates.Get("level_promoted_invoice")
    definition = wa_templates.MetaDefinition(template, DocumentHandle="4::h")
    assert definition["category"] == "UTILITY" and template.hold_minutes == 10 and template.button == "Pay Online"
    assert set(template.Fields()) <= set(template.examples)


def test_the_promote_button_invoices_the_book_and_sends_the_one_message():
    from app.models.models import AssessmentResult
    from app.services.assessment_engine_service import PromoteAssessmentStudentToNextLevel
    from tests.test_whatsapp_learning_messages import _graded

    db, admin = _ready()
    student = db.get(Student, "s1")
    student.current_level_id, student.current_module_id = "lvl-im3", "mod-im"
    db.commit()
    assignment = _assessment(db)
    attempt = _graded(db, assignment, result="CLEARED", percent=88.0, score=88)
    db.add(AssessmentResult(assessment_attempt_id=attempt.id, assessment_assignment_id=assignment.id, assessment_version_id=assignment.assessment_version_id,
                            blueprint_id=assignment.blueprint_id, student_id="s1", score=88, max_score=100, percentage=88, performance_band="GOOD",
                            result_status="CLEARED", cleared=True, level_cleared=True, completion_date=SUBMITTED))
    db.commit()
    result = PromoteAssessmentStudentToNextLevel(db, assignment.id, PromotedByUserId=admin.id)
    assert result["promoted"] is True and db.get(Student, "s1").current_level_id == "lvl-im4"
    task = db.query(BookInvoiceTask).one()
    assert task.status == "ISSUED" and task.target_level_code == "IM-L4"
    rows = _messages(db, "level_promoted_invoice")
    assert rows and rows[0].document_ref_id == task.invoice_id and _messages(db, "level_promoted") == [] and _messages(db, "invoice_issued") == []
    # The same result again: no second promotion, invoice or message.
    again = PromoteAssessmentStudentToNextLevel(db, assignment.id, PromotedByUserId=admin.id)
    assert again["alreadyPromoted"] is True and db.query(BookInvoiceTask).count() == 1 and len(_messages(db, "level_promoted_invoice")) == len(rows)
