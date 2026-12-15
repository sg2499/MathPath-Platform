"""The WhatsApp message templates, word for word as the client approved them
in "MathPath WhatsApp Parent Updates" (28 Nov 2026).

Each template is submitted to Meta from Payments > WhatsApp > Templates
(category UTILITY, English, named fields) and must show Approved there
before it can be switched on. Release 1 (2026-11-29): the 10 payment
templates. Release 2 adds the 8 learning templates.

Rules Meta applies, kept here:
  * field names are lower case with underscores, and every field in the
    body has an example value (Meta reviews the template with them);
  * the body may not start or end with a field;
  * a URL button may have one field, at the end of the address.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

FOOTER = "MathPath · Ace with Abacus"
LANGUAGE = "en"
PAY_BUTTON_BASE = "https://mock.mathpath.in/pay/"


@dataclass(frozen=True)
class Template:
    name: str
    title: str
    group: str  # PAYMENTS | LEARNING
    when: str
    body: str
    examples: dict[str, str]
    document: str | None = None  # INVOICE | RECEIPT: a PDF header
    document_label: str | None = None
    button: str | None = None  # "Pay Online" / "Try Again": opens the student's pay link
    # Sent at once even in quiet hours (approved: receipts exempt).
    quiet_hours_exempt: bool = False
    fields: tuple[str, ...] = field(default=())
    footer: str = FOOTER
    category: str = "UTILITY"
    # Made on the platform (2026-11-30) and sent by hand, not by an event.
    custom: bool = False
    # 2026-12-03: minutes a message waits before it may go. The invoice
    # message waits 10 and the receipt 5, so a slip corrected straight away
    # (cancelled, or a receipt edited) never reaches the parent, nor does its
    # cancellation or correction.
    hold_minutes: int = 0
    # 2026-12-09: no longer used (fee reminders go on the 16th and the 25th
    # only); kept so old messages still read correctly, never switched on.
    retired: bool = False

    def Fields(self) -> list[str]:
        return list(dict.fromkeys(re.findall(r"\{\{(\w+)\}\}", self.body)))


PAYMENTS: list[Template] = [
    Template(
        name="invoice_issued",
        title="Tax invoice issued",
        group="PAYMENTS",
        hold_minutes=10,
        when="An invoice is raised: monthly fee, books, late fee or any one-off.",
        document="INVOICE",
        document_label="Invoice PDF",
        button="Pay Online",
        body=(
            "Dear Parent,\nA tax invoice has been issued for {{student_name}} ({{student_id}}).\n\n"
            "Invoice no.: {{invoice_no}}\nFor: {{invoice_items}}\nAmount: ₹{{amount}}\nDue date: {{due_date}}\n\n"
            "The invoice is attached. You can pay online with the button below or at the centre."
        ),
        examples={"student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "invoice_no": "MP-INV-0001227",
                  "invoice_items": "Monthly fee, December 2026", "amount": "1,100.00", "due_date": "10 Dec 2026"},
    ),
    Template(
        name="payment_receipt",
        title="Money receipt",
        group="PAYMENTS",
        hold_minutes=5,
        when="A payment is recorded: cash, UPI, bank transfer or online.",
        document="RECEIPT",
        document_label="Receipt PDF",
        quiet_hours_exempt=True,
        body=(
            "Dear Parent,\nWe have received ₹{{amount}} for {{student_name}} ({{student_id}}) on {{payment_date}}, paid {{payment_mode}}.\n\n"
            "Receipt no.: {{receipt_no}}\nAgainst: {{invoice_nos}}\nBalance due: ₹{{balance_due}}\n\n"
            "The money receipt is attached. Thank you."
        ),
        examples={"amount": "1,100.00", "student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "payment_date": "5 Dec 2026",
                  "payment_mode": "by UPI", "receipt_no": "MP-MRCPT-1050", "invoice_nos": "MP-INV-0001227", "balance_due": "0.00"},
    ),
    Template(
        name="fee_due_reminder",
        title="Fee due soon",
        group="PAYMENTS",
        retired=True,
        when="No longer sent (until 9 Dec 2026: 3 days before the due date).",
        button="Pay Online",
        body=(
            "Dear Parent,\nThis is a reminder that ₹{{amount_due}} for {{student_name}} ({{student_id}}) is due on {{due_date}} (invoice {{invoice_nos}}).\n\n"
            "You can pay online with the button below or at the centre. If you have already paid, kindly ignore this message."
        ),
        examples={"amount_due": "1,100.00", "student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "due_date": "10 Dec 2026", "invoice_nos": "MP-INV-0001227"},
    ),
    Template(
        name="fee_overdue_first",
        title="Fee reminder (16th)",
        group="PAYMENTS",
        when="On the 16th at 5 pm, to families whose fees were due by the 15th and are still unpaid.",
        button="Pay Online",
        body=(
            "Dear Parent,\nThe fee of ₹{{amount_due}} for {{student_name}} ({{student_id}}) was due on {{due_date}} and has not been received yet (invoice {{invoice_nos}}).\n\n"
            "You can pay online with the button below or at the centre. If you have already paid, kindly ignore this message."
        ),
        examples={"amount_due": "1,100.00", "student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "due_date": "10 Dec 2026", "invoice_nos": "MP-INV-0001227"},
    ),
    Template(
        name="fee_overdue_second",
        title="Fee overdue: second reminder",
        group="PAYMENTS",
        retired=True,
        when="No longer sent (until 9 Dec 2026: 7 days after the due date).",
        button="Pay Online",
        body=(
            "Dear Parent,\nThis is a second reminder that ₹{{amount_due}} for {{student_name}} ({{student_id}}) is now {{days_overdue}} days overdue (due on {{due_date}}, invoice {{invoice_nos}}).\n\n"
            "We request you to clear the dues at the earliest, online with the button below or at the centre."
        ),
        examples={"amount_due": "1,100.00", "student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "days_overdue": "7", "due_date": "10 Dec 2026", "invoice_nos": "MP-INV-0001227"},
    ),
    Template(
        name="fee_overdue_final",
        title="Final fee reminder (25th)",
        group="PAYMENTS",
        when="On the 25th at 5 pm, to families whose fees are still unpaid.",
        button="Pay Online",
        body=(
            "Dear Parent,\nThis is a final reminder that ₹{{amount_due}} for {{student_name}} ({{student_id}}) has been overdue since {{due_date}} ({{days_overdue}} days).\n\n"
            "Please clear the dues by {{pay_by_date}}. If you need any help, call us on {{centre_phone}}. Thank you."
        ),
        examples={"amount_due": "1,100.00", "student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "due_date": "10 Dec 2026", "days_overdue": "15",
                  "pay_by_date": "1 Jan 2027", "centre_phone": "+91 98300 00000"},
    ),
    Template(
        name="online_payment_failed",
        title="Online payment failed",
        group="PAYMENTS",
        # 2026-12-09: a parent who tries again and pays within 5 minutes is
        # not told the first try failed.
        hold_minutes=5,
        when="Razorpay reports that an online payment did not go through.",
        button="Try Again",
        body=(
            "Dear Parent,\nAn online payment of ₹{{amount}} for {{student_name}} ({{student_id}}) on {{attempt_time}} did not go through.\n\n"
            "You can try again with the button below. If any amount was debited, please share the reference {{payment_ref}} with us on {{centre_phone}}. Thank you."
        ),
        examples={"amount": "1,100.00", "student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "attempt_time": "5 Dec 2026, 6:42 pm",
                  "payment_ref": "MPO-7F3K2Q", "centre_phone": "+91 98300 00000"},
    ),
    Template(
        name="invoice_cancelled",
        title="Invoice cancelled",
        group="PAYMENTS",
        when="An admin cancels an invoice.",
        body=(
            "Dear Parent,\nInvoice {{invoice_no}} dated {{invoice_date}} for {{student_name}} ({{student_id}}), amount ₹{{amount}}, has been cancelled and does not need to be paid.\n\n"
            "Updated balance due: ₹{{balance_due}}. Thank you."
        ),
        examples={"invoice_no": "MP-INV-0001227", "invoice_date": "1 Dec 2026", "student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "amount": "1,100.00", "balance_due": "0.00"},
    ),
    Template(
        name="receipt_cancelled",
        title="Receipt cancelled",
        group="PAYMENTS",
        when="An admin cancels a recorded payment.",
        body=(
            "Dear Parent,\nMoney receipt {{receipt_no}} dated {{receipt_date}} for {{student_name}} ({{student_id}}), amount ₹{{amount}}, has been cancelled.\n\n"
            "Updated balance due: ₹{{balance_due}}. For any questions, call us on {{centre_phone}}. Thank you."
        ),
        examples={"receipt_no": "MP-MRCPT-1050", "receipt_date": "5 Dec 2026", "student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "amount": "1,100.00",
                  "balance_due": "1,100.00", "centre_phone": "+91 98300 00000"},
    ),
    Template(
        name="receipt_corrected",
        title="Receipt corrected",
        group="PAYMENTS",
        when="An admin edits a recorded payment.",
        document="RECEIPT",
        document_label="Corrected receipt PDF",
        body=(
            "Dear Parent,\nMoney receipt {{receipt_no}} for {{student_name}} ({{student_id}}) has been corrected: ₹{{amount}}, paid {{payment_mode}} on {{payment_date}}.\n\n"
            "The corrected receipt is attached. Updated balance due: ₹{{balance_due}}. Thank you."
        ),
        examples={"receipt_no": "MP-MRCPT-1050", "student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "amount": "1,000.00",
                  "payment_mode": "in cash", "payment_date": "5 Dec 2026", "balance_due": "100.00"},
    ),
]

# Release 2 (2026-12-02): the 8 learning templates, as approved in the same
# document. Two small changes for Meta and for how levels are named: a level
# reads "Preparatory Level 3", so "the {{level}} assessment" (not "the
# {{level}} level assessment"); the 70% mock benchmark is the Settings value,
# {{benchmark}}; and assessment_cleared ends with a sentence, because a body
# may not end with a field.
LEARNING: list[Template] = [
    Template(
        name="practice_sheet_not_cleared",
        title="Practice sheet not cleared",
        group="LEARNING",
        when="A practice sheet is submitted below 70% and a re-attempt is open.",
        body=(
            "Dear Parent,\n{{student_name}} ({{student_id}}) did not clear practice sheet {{sheet_name}} ({{level}}).\n\n"
            "Attempt: {{attempt_label}} on {{date}}\nScore: {{correct}} of {{total}} correct ({{accuracy}}%)\nClearing mark: 70%\n\n"
            "A re-attempt is now open. Please make sure your child completes it carefully."
        ),
        examples={"student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "sheet_name": "Lesson 4, DPS 2: Add/Less 3D,3R (Abacus)",
                  "level": "Preparatory Level 3", "attempt_label": "Original", "date": "5 Dec 2026", "correct": "12", "total": "20", "accuracy": "60"},
    ),
    # 2026-12-03 (Shailesh): at 9 pm, a sheet scheduled for today and not
    # submitted. A sheet submitted on its scheduled day (India time) is on
    # time and earns the punctuality bonus; from the next day it is late.
    # Sent even in quiet hours, and never after 11:30 pm (sender "_send_by").
    Template(
        name="practice_sheet_not_submitted",
        title="Practice sheet not submitted today",
        group="LEARNING",
        when="At 9 pm, when a practice sheet scheduled for today has not been submitted.",
        quiet_hours_exempt=True,
        body=(
            "Dear Parent,\n{{student_name}} ({{student_id}}) has not yet submitted today's {{level}} practice: {{sheets}}.\n\n"
            "Please help your child finish it before 12 midnight tonight. Practice submitted on its scheduled day earns punctuality points; "
            "from tomorrow it will count as late and those points will be lost.\n\n"
            "Thank you."
        ),
        examples={"student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "level": "Preparatory Level 3", "sheets": "Lesson 4, DPS 2"},
    ),
    Template(
        name="practice_sheet_tries_used",
        title="Practice sheet: all tries used",
        group="LEARNING",
        when="A practice sheet is still below 70% after every automatic re-attempt.",
        body=(
            "Dear Parent,\n{{student_name}} ({{student_id}}) has not cleared practice sheet {{sheet_name}} ({{level}}) after {{attempt_count}} attempts.\n\n"
            "Best score: {{best_accuracy}}%\nClearing mark: 70%\n\n"
            "The teacher will review the work and decide the next step."
        ),
        examples={"student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "sheet_name": "Lesson 4, DPS 2: Add/Less 3D,3R (Abacus)",
                  "level": "Preparatory Level 3", "attempt_count": "3", "best_accuracy": "65"},
    ),
    Template(
        name="assessment_assigned",
        title="Assessment assigned",
        group="LEARNING",
        when="A level assessment is assigned, or its date or time is changed.",
        body=(
            "Dear Parent,\n{{student_name}} ({{student_id}}) has been assigned the {{level}} assessment.\n\n"
            "Date and time: {{schedule}}\n\n"
            "Please make sure your child takes the assessment on time. If the date changes, we will send you the new one."
        ),
        examples={"student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "level": "Preparatory Level 3", "schedule": "12 Dec 2026, 10:00 am"},
    ),
    Template(
        name="assessment_cleared",
        title="Assessment cleared",
        group="LEARNING",
        when="A submitted assessment scores 70% or more.",
        body=(
            "Dear Parent,\nWe are pleased to share that {{student_name}} ({{student_id}}) has cleared the {{level}} assessment.\n\n"
            "Taken on: {{date}}\nScore: {{score}} of {{max_score}} ({{percent}}%)\nResult: {{result_band}}\n\n"
            "Thank you for your support."
        ),
        examples={"student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "level": "Preparatory Level 3", "date": "12 Dec 2026",
                  "score": "86", "max_score": "100", "percent": "86", "result_band": "Excellent"},
    ),
    Template(
        name="assessment_not_cleared",
        title="Assessment not cleared",
        group="LEARNING",
        when="A submitted assessment scores below 70%.",
        body=(
            "Dear Parent,\n{{student_name}} ({{student_id}}) did not clear the {{level}} assessment.\n\n"
            "Taken on: {{date}}\nScore: {{score}} of {{max_score}} ({{percent}}%)\nClearing mark: 70%\n\n"
            "Our team will review the result and arrange a re-attempt. We will inform you of the date."
        ),
        examples={"student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "level": "Preparatory Level 3", "date": "12 Dec 2026",
                  "score": "58", "max_score": "100", "percent": "58"},
    ),
    Template(
        name="assessment_reattempt_assigned",
        title="Assessment re-attempt assigned",
        group="LEARNING",
        when="A re-attempt is approved and assigned, or its date or time is changed.",
        body=(
            "Dear Parent,\nA re-attempt of the {{level}} assessment has been assigned to {{student_name}} ({{student_id}}).\n\n"
            "Attempt: {{attempt_no}}\nDate and time: {{schedule}}\n\n"
            "Please make sure your child prepares well and takes it on time."
        ),
        examples={"level": "Preparatory Level 3", "student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "attempt_no": "2", "schedule": "19 Dec 2026, 10:00 am"},
    ),
    Template(
        name="mock_below_benchmark",
        title="Mock test below benchmark",
        group="LEARNING",
        when="A submitted mock test scores below the benchmark set in Settings (70%).",
        body=(
            "Dear Parent,\n{{student_name}} ({{student_id}}) scored below the {{benchmark}}% benchmark in the mock test {{mock_name}}.\n\n"
            "Taken on: {{date}}\nScore: {{score}} of {{max_score}} ({{percent}}%)\nAccuracy: {{accuracy}}%\n\n"
            "Regular practice before the next mock will help your child improve."
        ),
        examples={"student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "benchmark": "70", "mock_name": "Intermediate Level 1 Mock 3",
                  "date": "12 Dec 2026", "score": "45", "max_score": "100", "percent": "45", "accuracy": "52"},
    ),
    Template(
        name="level_promoted",
        title="Promoted to a new level",
        group="LEARNING",
        when="A student is promoted after clearing the level.",
        body=(
            "Dear Parent,\nCongratulations! {{student_name}} ({{student_id}}) has been promoted from {{old_level}} to {{new_level}} on {{date}}.\n\n"
            "Lessons for the new level begin now. Thank you for your support."
        ),
        examples={"student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "old_level": "Preparatory Level 3", "new_level": "Preparatory Level 4", "date": "12 Dec 2026"},
    ),
    # 2026-12-15 (Shailesh): one message at promotion with the new level's
    # book invoice, its PDF and the Pay Online button. Until Meta approves it
    # (it switches itself on then: AUTO_SWITCH_ON), "level_promoted" and
    # "invoice_issued" go one after the other instead.
    Template(
        name="level_promoted_invoice",
        title="Promoted, with the new level's book invoice",
        group="LEARNING",
        hold_minutes=10,
        when="A student is promoted and the new level's book is invoiced.",
        document="INVOICE",
        document_label="Invoice PDF",
        button="Pay Online",
        body=(
            "Dear Parent,\nCongratulations! {{student_name}} ({{student_id}}) has been promoted from {{old_level}} to {{new_level}} on {{date}}.\n\n"
            "The invoice for the new level's book is attached.\nInvoice no.: {{invoice_no}}\nFor: {{invoice_items}}\nAmount: ₹{{amount}}\nDue date: {{due_date}}\n\n"
            "You can pay online with the button below or at the centre. Thank you for your support."
        ),
        examples={"student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "old_level": "Preparatory Level 3", "new_level": "Preparatory Level 4",
                  "date": "12 Dec 2026", "invoice_no": "MP-INV-0001379", "invoice_items": "Preparatory Level 4 Content Charges", "amount": "500.00",
                  "due_date": "22 Dec 2026"},
    ),
]

# Switched on by themselves once Meta approves them (unless an admin has set
# the switch either way first).
AUTO_SWITCH_ON: tuple[str, ...] = ("level_promoted_invoice",)

ALL: list[Template] = list(PAYMENTS) + list(LEARNING)
BY_NAME: dict[str, Template] = {Item.name: Item for Item in ALL}


def Get(Name: str) -> Template:
    return BY_NAME[Name]


def Render(Item: Template, Params: dict[str, str]) -> str:
    """The message as the parent reads it (for the log and previews)."""
    return re.sub(r"\{\{(\w+)\}\}", lambda Match: str(Params.get(Match.group(1), "")), Item.body)


def MetaDefinition(Item: Template, *, DocumentHandle: str | None = None) -> dict:
    """The body of Meta's "create message template" call."""
    Components: list[dict] = []
    if Item.document:
        Header: dict = {"type": "HEADER", "format": "DOCUMENT"}
        if DocumentHandle:
            Header["example"] = {"header_handle": [DocumentHandle]}
        Components.append(Header)
    Components.append({
        "type": "BODY",
        "text": Item.body,
        "example": {"body_text_named_params": [{"param_name": Name, "example": Item.examples[Name]} for Name in Item.Fields()]},
    })
    if Item.footer:
        Components.append({"type": "FOOTER", "text": Item.footer})
    if Item.button:
        Components.append({
            "type": "BUTTONS",
            "buttons": [{"type": "URL", "text": Item.button, "url": PAY_BUTTON_BASE + "{{1}}", "example": [PAY_BUTTON_BASE + "a1b2c3d4e5f6"]}],
        })
    return {
        "name": Item.name,
        "language": LANGUAGE,
        "category": Item.category,
        "parameter_format": "NAMED",
        "components": Components,
    }


def FieldAtEdge(Body: str) -> bool:
    """Meta refuses a template whose text starts or ends with a field
    ("Leading or Trailing Params Not Allowed", subcode 2388299), and it
    counts a field followed only by punctuation ("... on {{phone}}.") as
    the end. Letters or digits must come before the first field and after
    the last one."""
    Fields = list(re.finditer(r"{{\s*[a-z0-9_]+\s*}}", Body))
    if not Fields:
        return False
    Before = Body[: Fields[0].start()]
    After = Body[Fields[-1].end():]
    return not re.search(r"[A-Za-z0-9]", Before) or not re.search(r"[A-Za-z0-9]", After)


def CheckDefinitions() -> list[str]:
    """Problems Meta would refuse a template for (run by the tests)."""
    Problems: list[str] = []
    for Item in ALL:
        Fields = Item.Fields()
        for Name in Fields:
            if not re.fullmatch(r"[a-z][a-z0-9_]*", Name):
                Problems.append(f"{Item.name}: field {Name} is not lower case with underscores")
            if Name not in Item.examples:
                Problems.append(f"{Item.name}: field {Name} has no example")
        for Name in Item.examples:
            if Name not in Fields:
                Problems.append(f"{Item.name}: example {Name} is not a field")
        if FieldAtEdge(Item.body):
            Problems.append(f"{Item.name}: the body starts or ends with a field")
        if len(Item.body) > 1024:
            Problems.append(f"{Item.name}: the body is over 1,024 characters")
        if "\n\n\n" in Item.body:
            Problems.append(f"{Item.name}: three line breaks in a row")
    return Problems


# ---------------------------------------------------------------------------
# Wording edited on the platform, and templates made there (2026-11-30)
# ---------------------------------------------------------------------------

# Filled in for every student by the platform in a template made on the
# platform; any other field is typed once when the template is sent.
AUTO_FIELDS: dict[str, str] = {
    "student_name": "Aarav Sharma",
    "student_id": "MP-ST-0104",
    "centre_phone": "+91 79809 18759",
}
MAX_BODY = 1024
MAX_FOOTER = 60
MAX_BUTTON = 25
FIELD_NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")


def BodyFields(Body: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"\{\{(\w+)\}\}", Body or "")))


def CheckWording(Body: str, *, Footer: str | None, ButtonText: str | None, Allowed: set[str] | None, Examples: dict[str, str]) -> list[str]:
    """What Meta would refuse in a wording, in words for the admin page.
    `Allowed`: the fields the platform can fill for this template (None for
    a template made on the platform, where any field name may be used)."""
    Problems: list[str] = []
    Body = Body or ""
    if not Body.strip():
        return ["Write the message."]
    if len(Body) > MAX_BODY:
        Problems.append(f"The message is {len(Body):,} characters; WhatsApp allows {MAX_BODY:,}.")
    if "\n\n\n" in Body:
        Problems.append("Leave at most one empty line between paragraphs.")
    Stray = re.sub(r"\{\{\w+\}\}", "", Body)
    if "{{" in Stray or "}}" in Stray:
        Problems.append("A field is written wrongly: use two curly brackets around a name, like {{student_name}}.")
    Fields = BodyFields(Body)
    # 2026-12-02: Meta refuses a template that uses the same field twice
    # ("BODY is missing expected field(s) (example)", subcode 2388043).
    Repeated = [Name for Name in Fields if len(re.findall(r"\{\{" + re.escape(Name) + r"\}\}", Body)) > 1]
    for Name in Repeated:
        Problems.append(f"{{{{{Name}}}}} is used more than once. Meta refuses that: use it once and write the rest in words, like \"your child\".")
    for Name in Fields:
        if not FIELD_NAME.fullmatch(Name):
            Problems.append(f"{{{{{Name}}}}}: field names are small letters, digits and underscores, starting with a letter.")
        elif Allowed is not None and Name not in Allowed:
            Problems.append(f"{{{{{Name}}}}} is not a detail the platform fills in for this message.")
        elif not str(Examples.get(Name, "")).strip():
            Problems.append(f"Give an example for {{{{{Name}}}}}: Meta reviews the message with it.")
    if FieldAtEdge(Body):
        Problems.append("Meta refuses a message that starts or ends with a field: add words before the first field and after the last one.")
    if Fields and len(Stray.split()) < 2 * len(Fields):
        Problems.append("Meta refuses a message with too many fields for its length: add more words or use fewer fields.")
    if Footer is not None:
        if len(Footer) > MAX_FOOTER:
            Problems.append(f"The footer is {len(Footer)} characters; WhatsApp allows {MAX_FOOTER}.")
        if "{{" in Footer or "\n" in Footer:
            Problems.append("The footer is one line of plain text, without fields.")
    if ButtonText is not None:
        if not ButtonText.strip():
            Problems.append("Write the button text.")
        elif len(ButtonText) > MAX_BUTTON:
            Problems.append(f"The button text is {len(ButtonText)} characters; WhatsApp allows {MAX_BUTTON}.")
    return Problems


def _Json(Text: str | None) -> dict:
    import json

    try:
        Value = json.loads(Text or "{}")
        return Value if isinstance(Value, dict) else {}
    except ValueError:
        return {}


def FromState(State) -> Template | None:
    """The template as it now stands: the code's built-in one with any
    wording edited on the platform, or one made on the platform."""
    if State is None:
        return None
    if not State.custom:
        Base = BY_NAME.get(State.name)
        if Base is None:
            return None
        return Template(
            name=Base.name, title=Base.title, group=Base.group, when=Base.when,
            body=State.body or Base.body, examples=Base.examples, document=Base.document,
            document_label=Base.document_label,
            button=(State.button_text or Base.button) if Base.button else None,
            quiet_hours_exempt=Base.quiet_hours_exempt,
            footer=Base.footer if State.footer is None else State.footer,
            category=Base.category,
            hold_minutes=Base.hold_minutes,
            retired=Base.retired,
        )
    Examples = {**AUTO_FIELDS, **{str(Key): str(Value) for Key, Value in _Json(State.examples_json).items()}}
    return Template(
        name=State.name, title=State.title or State.name, group="CUSTOM", when="Sent by hand to the students you choose.",
        body=State.body or "", examples={Name: Examples.get(Name, "") for Name in BodyFields(State.body or "")},
        footer=State.footer or "", category=(State.category or "UTILITY"), custom=True,
    )


def Effective(Db, Name: str) -> Template | None:
    from app.models.whatsapp import WhatsAppTemplateState

    State = Db.get(WhatsAppTemplateState, Name)
    if State is not None:
        return FromState(State)
    return BY_NAME.get(Name)


def EffectiveAll(Db) -> list[Template]:
    """Built-in templates (with edits) first, then those made on the platform."""
    from app.models.whatsapp import WhatsAppTemplateState

    States = {Row.name: Row for Row in Db.query(WhatsAppTemplateState).all()}
    Result = [FromState(States[Item.name]) if Item.name in States else Item for Item in ALL]
    Custom = sorted((Row for Row in States.values() if Row.custom), key=lambda Row: (Row.created_at is None, Row.created_at or 0, Row.name))
    Result.extend(Item for Item in (FromState(Row) for Row in Custom) if Item is not None)
    return [Item for Item in Result if Item is not None]
