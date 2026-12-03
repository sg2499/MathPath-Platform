"""WhatsApp templates edited and made on the platform (2026-11-30): edit
wording (Meta's limits, review hold), go back to the original, new templates
(Utility / Marketing), sending them by hand, and deleting them. Meta is
replaced by FakeWhatsApp."""

import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.models import PaymentCentre, Student
from app.models.models import Batch, StudentBatch
from app.models.whatsapp import WhatsAppBroadcast, WhatsAppMessage, WhatsAppTemplateState
from app.services.whatsapp import admin as wa_admin
from app.services.whatsapp import client as wa_client
from app.services.whatsapp import outbox, sender
from app.services.whatsapp import template_admin as ta
from app.services.whatsapp import templates as wa_templates
from tests.test_payments_phase2_invoices import _code
from tests.test_whatsapp_release1 import (  # noqa: F401  (autouse fixtures: Meta and Razorpay faked)
    NOON_IST, TEST_PHONE, _messages, _razorpay, _send, _wa, _world_on,
)

HOLIDAY = "Dear Parent,\nClasses for {{student_name}} ({{student_id}}) are off on {{holiday_date}} for {{occasion}}. Classes resume the next day."


def _approved_on_meta(db, name, meta_id="tpl-1"):
    state = db.get(WhatsAppTemplateState, name) or WhatsAppTemplateState(name=name)
    state.status, state.category, state.meta_id = "APPROVED", "UTILITY", meta_id
    db.add(state)
    db.commit()
    return state


def _templates(payload, key="templates"):
    return {item["name"]: item for item in payload[key]}


# --- editing a built-in template -------------------------------------------------

def test_editing_an_approved_template_sends_it_to_meta_and_its_messages_wait_for_the_review(_wa):
    db, admin = _world_on(generate=False)
    _approved_on_meta(db, "payment_receipt", "tpl-receipt")
    new_body = wa_templates.Get("payment_receipt").body.replace("Thank you.", "Thank you for staying with MathPath.")
    payload = ta.EditTemplate(db, Name="payment_receipt", Body=new_body, Footer=None, ButtonText=None, Examples=None, Actor=admin)
    item = _templates(payload)["payment_receipt"]
    assert item["status"] == "PENDING" and item["edited"] is True and item["body"] == new_body
    assert item["editsUsed"] == 1 and item["editable"] is False  # in review now
    meta_id, components = _wa.edited[-1]
    assert meta_id == "tpl-receipt" and components[0]["format"] == "DOCUMENT" and components[0]["example"]["header_handle"] == ["4::sample-handle"]
    assert next(part for part in components if part["type"] == "BODY")["text"] == new_body
    # A message queued while Meta reviews an edit waits, without using a try.
    _approved_on_meta(db, "invoice_cancelled", "tpl-ic")
    new_cancelled = wa_templates.Get("invoice_cancelled").body.replace("Thank you.", "Thank you for your understanding.")
    ta.EditTemplate(db, Name="invoice_cancelled", Body=new_cancelled, Footer=None, ButtonText=None, Examples=None, Actor=admin)
    queued = outbox.Enqueue(db, "invoice_cancelled", db.get(Student, "s1"), wa_templates.Get("invoice_cancelled").examples, "invoice_cancelled:edit-test")
    db.commit()
    assert len(queued) == 2
    _send(db, NOON_IST)
    rows = _messages(db, "invoice_cancelled")
    assert all(row.status == "QUEUED" and row.attempts == 0 for row in rows) and _wa.sent == []
    # Meta approves the edit: the messages go, filled into the new wording.
    db.get(WhatsAppTemplateState, "invoice_cancelled").status = "APPROVED"
    for row in rows:
        row.next_attempt_at = NOON_IST
    db.commit()
    assert sender.SendDue(db, Now=NOON_IST + timedelta(minutes=1)) == 2
    assert wa_admin.MessageLog(db, Filters={"template": "invoice_cancelled", "period": "all"})["events"][0]["text"].endswith("Thank you for your understanding.")


def test_meta_allows_one_edit_a_day_and_ten_in_thirty_days(_wa):
    db, admin = _world_on(generate=False)
    state = _approved_on_meta(db, "invoice_cancelled", "tpl-ic")
    now = datetime.now(timezone.utc)
    state.edits_json = json.dumps([(now - timedelta(hours=3)).isoformat()])
    db.commit()
    body = wa_templates.Get("invoice_cancelled").body.replace("Thank you.", "Thank you for your patience.")
    with pytest.raises(HTTPException) as excinfo:
        ta.EditTemplate(db, Name="invoice_cancelled", Body=body, Footer=None, ButtonText=None, Examples=None, Actor=admin)
    assert _code(excinfo) == "EDIT_LIMIT"
    state.edits_json = json.dumps([(now - timedelta(days=day, hours=1)).isoformat() for day in range(1, 11)])
    db.commit()
    with pytest.raises(HTTPException) as excinfo:
        ta.EditTemplate(db, Name="invoice_cancelled", Body=body, Footer=None, ButtonText=None, Examples=None, Actor=admin)
    assert _code(excinfo) == "EDIT_LIMIT"
    assert _wa.edited == []


def test_a_wording_meta_would_refuse_is_stopped_here_with_a_clear_reason(_wa):
    db, admin = _world_on(generate=False)
    _approved_on_meta(db, "invoice_cancelled")
    cases = {
        "Invoice {{invoice_no}} has been cancelled. Balance due: ₹{{balance_due}}.": "starts or ends with a field",
        "Dear Parent, invoice {{invoice_no}} for {{bank_account}} has been cancelled. Thank you.": "not a detail the platform fills in",
        "Dear Parent,\n\n\nInvoice {{invoice_no}} has been cancelled. Thank you.": "at most one empty line",
        "Dear Parent, invoice {{invoice_no} has been cancelled. Thank you.": "written wrongly",
    }
    for body, reason in cases.items():
        with pytest.raises(HTTPException) as excinfo:
            ta.EditTemplate(db, Name="invoice_cancelled", Body=body, Footer=None, ButtonText=None, Examples=None, Actor=admin)
        assert reason in excinfo.value.detail["message"] if isinstance(excinfo.value.detail, dict) else reason in str(excinfo.value.detail)
    with pytest.raises(HTTPException) as excinfo:
        ta.EditTemplate(db, Name="invoice_cancelled", Body=wa_templates.Get("invoice_cancelled").body, Footer=None, ButtonText=None, Examples=None, Actor=admin)
    assert _code(excinfo) == "NOTHING_CHANGED"
    assert _wa.edited == []


def test_meta_refusing_an_edit_changes_nothing(_wa):
    db, admin = _world_on(generate=False)
    _approved_on_meta(db, "invoice_cancelled", "tpl-ic")
    _wa.fail = wa_client.WhatsAppError("Leading or Trailing Params Not Allowed: Variables can't be at the start or end of the template.", Code="100", Status=400)
    body = wa_templates.Get("invoice_cancelled").body.replace("Thank you.", "Thank you kindly.")
    with pytest.raises(HTTPException) as excinfo:
        ta.EditTemplate(db, Name="invoice_cancelled", Body=body, Footer=None, ButtonText=None, Examples=None, Actor=admin)
    assert _code(excinfo) == "META_REFUSED"
    state = db.get(WhatsAppTemplateState, "invoice_cancelled")
    assert state.status == "APPROVED" and state.body is None and not state.edits_json


def test_a_template_not_yet_sent_to_meta_is_changed_here_and_back_to_the_original(_wa):
    db, admin = _world_on(generate=False)
    db.query(WhatsAppTemplateState).delete()
    db.commit()
    payload = ta.EditTemplate(db, Name="invoice_issued", Body=wa_templates.Get("invoice_issued").body + " We look forward to seeing you.",
                              Footer="MathPath", ButtonText="Pay Now", Examples=None, Actor=admin)
    item = _templates(payload)["invoice_issued"]
    assert item["status"] == "NOT_SUBMITTED" and item["button"] == "Pay Now" and item["footer"] == "MathPath" and _wa.edited == []
    definition = wa_templates.MetaDefinition(wa_templates.Effective(db, "invoice_issued"))
    assert definition["components"][-1]["buttons"][0]["text"] == "Pay Now"
    payload = ta.ResetTemplate(db, Name="invoice_issued", Actor=admin)
    item = _templates(payload)["invoice_issued"]
    assert item["edited"] is False and item["body"] == wa_templates.Get("invoice_issued").body
    state = db.get(WhatsAppTemplateState, "invoice_issued")
    assert state.body is None and state.footer is None and state.button_text is None


def test_sync_takes_a_wording_changed_in_whatsapp_manager(_wa):
    db, admin = _world_on(generate=False)
    edited = wa_templates.Get("invoice_cancelled").body.replace("Thank you.", "With regards.")
    _wa.remote = [{"id": "9", "name": "invoice_cancelled", "status": "APPROVED", "category": "UTILITY", "language": "en",
                   "components": [{"type": "BODY", "text": edited}, {"type": "FOOTER", "text": wa_templates.FOOTER}]}]
    wa_admin.SyncTemplates(db)
    assert wa_templates.Effective(db, "invoice_cancelled").body == edited
    _wa.remote[0]["components"][0]["text"] = "Dear Parent, {{unknown_field}} changed. Thank you."
    wa_admin.SyncTemplates(db)
    assert wa_templates.Effective(db, "invoice_cancelled").body == edited  # a field the platform can't fill is not taken


# --- new templates made on the platform ----------------------------------------

def _new_holiday(db, admin, category="UTILITY"):
    return ta.CreateTemplate(db, Title="Holiday notice", Category=category, Body=HOLIDAY, Footer=None,
                             Examples={"holiday_date": "25 Dec 2026", "occasion": "Christmas"}, Actor=admin)


def test_a_new_template_goes_to_meta_with_examples_and_lists_as_custom(_wa):
    db, admin = _world_on(generate=False)
    payload = _new_holiday(db, admin)
    assert payload["name"] == "holiday_notice"
    custom = _templates(payload, "custom")["holiday_notice"]
    assert custom["status"] == "PENDING" and custom["custom"] is True and custom["category"] == "UTILITY"
    sent = _wa.created[-1]
    assert sent["name"] == "holiday_notice" and sent["category"] == "UTILITY"
    examples = {part["param_name"]: part["example"] for part in sent["components"][0]["example"]["body_text_named_params"]}
    assert examples == {"student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "holiday_date": "25 Dec 2026", "occasion": "Christmas"}
    again = _new_holiday(db, admin, category="MARKETING")
    assert again["name"] == "holiday_notice_2" and _wa.created[-1]["category"] == "MARKETING"
    with pytest.raises(HTTPException) as excinfo:
        ta.CreateTemplate(db, Title="Notice", Category="UTILITY", Body=HOLIDAY, Footer=None, Examples={"holiday_date": "25 Dec 2026"}, Actor=admin)
    assert "example for {{occasion}}" in str(excinfo.value.detail)


def test_sending_a_new_template_by_hand_to_everyone_a_centre_a_batch_or_chosen_students(_wa):
    db, admin = _world_on(generate=False, consent=("s1", "s2"))
    _new_holiday(db, admin)
    _approved_on_meta(db, "holiday_notice", "tpl-h")
    values = {"holiday_date": "25 Dec 2026", "occasion": "Christmas"}
    preview = ta.SendPreview(db, Name="holiday_notice", Audience={"kind": "ALL"}, Values=values)
    assert preview["students"] == 2 and preview["messages"] == 3 and preview["testMode"] is False  # s1 has two numbers
    assert preview["sample"].startswith("Dear Parent,\nClasses for Aarav Sen (MP-S1) are off on 25 Dec 2026 for Christmas.")
    assert preview["estimatedCost"] == f"{3 * 0.115 * 1.18:,.2f}"
    centre = db.query(PaymentCentre).filter(PaymentCentre.code == "RAJARHAT").one()
    assert ta.SendPreview(db, Name="holiday_notice", Audience={"kind": "CENTRE", "centreId": centre.id}, Values=values)["students"] == 1
    db.add(Batch(id="b1", batch_name="Saturday 10 am", batch_code="SAT10", is_active=True))
    db.add(StudentBatch(student_id="s2", batch_id="b1", is_active=True))
    db.commit()
    assert ta.SendPreview(db, Name="holiday_notice", Audience={"kind": "BATCH", "batchId": "b1"}, Values=values)["students"] == 1
    options = ta.AudienceOptions(db)
    assert options["allStudents"] == 2 and {row["name"] for row in options["batches"]} == {"Saturday 10 am"}
    result = ta.SendCustom(db, Name="holiday_notice", Audience={"kind": "STUDENTS", "studentIds": ["s1", "s2"]}, Values=values,
                           RequestId="3f1c2a7e-0d4b-4c38-9b4e-6c2f1d0a9e11", Actor=admin)
    assert result == {"broadcastId": "3f1c2a7e-0d4b-4c38-9b4e-6c2f1d0a9e11", "students": 2, "messages": 3, "testMode": False, "repeated": False}
    repeat = ta.SendCustom(db, Name="holiday_notice", Audience={"kind": "ALL"}, Values=values, RequestId="3f1c2a7e-0d4b-4c38-9b4e-6c2f1d0a9e11", Actor=admin)
    assert repeat["repeated"] is True and len(_messages(db, "holiday_notice")) == 3
    assert _send(db, NOON_IST) == 3
    body = next(part for part in _wa.sent[0]["components"] if part["type"] == "body")
    assert {p["parameter_name"]: p["text"] for p in body["parameters"]} == {"student_name": "Aarav Sen", "student_id": "MP-S1", "holiday_date": "25 Dec 2026", "occasion": "Christmas"}
    assert db.query(WhatsAppBroadcast).count() == 1
    # Send To Parents shows past sends with a readable audience (2026-12-01).
    ta.SendCustom(db, Name="holiday_notice", Audience={"kind": "BATCH", "batchId": "b1"}, Values=values, RequestId=None, Actor=admin)
    ta.SendCustom(db, Name="holiday_notice", Audience={"kind": "CENTRE", "centreId": centre.id}, Values=values, RequestId=None, Actor=admin)
    history = ta.ListBroadcasts(db)["items"]
    assert {row["audienceLabel"] for row in history} == {"2 chosen students", "Batch: Saturday 10 am", f"Centre: {centre.name}"}
    assert all(row["templateTitle"] and row["messages"] >= 1 for row in history)


def test_hand_sends_need_values_approval_and_whatsapp_on_and_go_once_in_test_mode(_wa):
    db, admin = _world_on(generate=False, test_mode=True, consent=("s1", "s2"))
    _new_holiday(db, admin)
    with pytest.raises(HTTPException) as excinfo:
        ta.SendCustom(db, Name="holiday_notice", Audience={"kind": "ALL"}, Values={}, RequestId=None, Actor=admin)
    assert _code(excinfo) == "TEMPLATE_NOT_APPROVED"
    _approved_on_meta(db, "holiday_notice")
    with pytest.raises(HTTPException) as excinfo:
        ta.SendCustom(db, Name="holiday_notice", Audience={"kind": "ALL"}, Values={"holiday_date": "25 Dec"}, RequestId=None, Actor=admin)
    assert "Fill in {{occasion}}" in str(excinfo.value.detail)
    with pytest.raises(HTTPException) as excinfo:
        ta.SendCustom(db, Name="holiday_notice", Audience={"kind": "ALL"}, Values={"holiday_date": "25 Dec", "occasion": "Christmas\nEve"}, RequestId=None, Actor=admin)
    assert "one line" in str(excinfo.value.detail)
    # Test mode: one sample to the test phone, not one per student.
    result = ta.SendCustom(db, Name="holiday_notice", Audience={"kind": "ALL"}, Values={"holiday_date": "25 Dec", "occasion": "Christmas"}, RequestId=None, Actor=admin)
    assert result["testMode"] is True and result["messages"] == 1
    assert [row.to_e164 for row in _messages(db, "holiday_notice")] == [TEST_PHONE]
    outbox.GetSettings(db).enabled = False
    db.commit()
    with pytest.raises(HTTPException) as excinfo:
        ta.SendCustom(db, Name="holiday_notice", Audience={"kind": "ALL"}, Values={"holiday_date": "25 Dec", "occasion": "Christmas"}, RequestId=None, Actor=admin)
    assert _code(excinfo) == "WHATSAPP_OFF"
    with pytest.raises(HTTPException) as excinfo:
        ta.SendCustom(db, Name="invoice_issued", Audience={"kind": "ALL"}, Values={}, RequestId=None, Actor=admin)
    assert _code(excinfo) == "TEMPLATE_NOT_FOUND"


def test_marketing_templates_are_priced_as_marketing(_wa):
    db, admin = _world_on(generate=False)
    _new_holiday(db, admin, category="MARKETING")
    state = _approved_on_meta(db, "holiday_notice")
    state.category = "MARKETING"
    db.commit()
    preview = ta.SendPreview(db, Name="holiday_notice", Audience={"kind": "ALL"}, Values=None)
    assert preview["category"] == "MARKETING" and preview["messages"] == 2
    assert preview["estimatedCost"] == f"{2 * 0.7846 * 1.18:,.2f}"
    assert "[holiday_date]" in preview["sample"]


def test_deleting_a_template_made_here_removes_it_from_meta_and_stops_its_waiting_messages(_wa):
    db, admin = _world_on(generate=False)
    _new_holiday(db, admin)
    _approved_on_meta(db, "holiday_notice", "tpl-h")
    ta.SendCustom(db, Name="holiday_notice", Audience={"kind": "ALL"}, Values={"holiday_date": "25 Dec", "occasion": "Christmas"}, RequestId=None, Actor=admin)
    payload = ta.DeleteTemplate(db, Name="holiday_notice", Actor=admin)
    assert payload["custom"] == [] and _wa.deleted == [("holiday_notice", "tpl-h")]
    assert {row.status for row in _messages(db, "holiday_notice")} == {"FAILED"}
    with pytest.raises(HTTPException) as excinfo:
        ta.DeleteTemplate(db, Name="invoice_issued", Actor=admin)
    assert _code(excinfo) == "NOT_CUSTOM"


def test_the_template_routes(_wa):
    from fastapi.testclient import TestClient

    from app.database import get_db
    from app.dependencies import get_current_user
    from app.main import app

    db, admin = _world_on(generate=False)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        client = TestClient(app)
        made = client.post("/api/admin/payments/whatsapp/templates/custom", json={
            "title": "Holiday notice", "category": "UTILITY", "body": HOLIDAY, "examples": {"holiday_date": "25 Dec 2026", "occasion": "Christmas"}})
        assert made.status_code == 200 and made.json()["name"] == "holiday_notice"
        assert client.get("/api/admin/payments/whatsapp/audience").json()["allStudents"] == 2
        assert client.post("/api/admin/payments/whatsapp/templates/holiday_notice/send-preview", json={"audience": {"kind": "ALL"}}).status_code == 409
        bad = client.post("/api/admin/payments/whatsapp/templates/invoice_cancelled/edit", json={"body": "{{invoice_no}} cancelled"})
        assert bad.status_code == 422
        assert client.get("/api/admin/payments/whatsapp/broadcasts").json() == {"items": []}
        assert client.post("/api/admin/payments/whatsapp/templates/holiday_notice/delete").status_code == 200
    finally:
        app.dependency_overrides.clear()
