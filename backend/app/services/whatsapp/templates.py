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

    def Fields(self) -> list[str]:
        return list(dict.fromkeys(re.findall(r"\{\{(\w+)\}\}", self.body)))


PAYMENTS: list[Template] = [
    Template(
        name="invoice_issued",
        title="Tax invoice issued",
        group="PAYMENTS",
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
        when="A payment is recorded: cash, UPI, online, or advance applied.",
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
        when="3 days before the due date, only if the invoice is still unpaid.",
        button="Pay Online",
        body=(
            "Dear Parent,\nThis is a reminder that ₹{{amount_due}} for {{student_name}} ({{student_id}}) is due on {{due_date}} (invoice {{invoice_nos}}).\n\n"
            "You can pay online with the button below or at the centre. If you have already paid, kindly ignore this message."
        ),
        examples={"amount_due": "1,100.00", "student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "due_date": "10 Dec 2026", "invoice_nos": "MP-INV-0001227"},
    ),
    Template(
        name="fee_overdue_first",
        title="Fee overdue: first reminder",
        group="PAYMENTS",
        when="1 day after the due date, if unpaid.",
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
        when="7 days after the due date, if still unpaid.",
        button="Pay Online",
        body=(
            "Dear Parent,\nThis is a second reminder that ₹{{amount_due}} for {{student_name}} ({{student_id}}) is now {{days_overdue}} days overdue (due on {{due_date}}, invoice {{invoice_nos}}).\n\n"
            "We request you to clear the dues at the earliest, online with the button below or at the centre."
        ),
        examples={"amount_due": "1,100.00", "student_name": "Aarav Sharma", "student_id": "MP-ST-0104", "days_overdue": "7", "due_date": "10 Dec 2026", "invoice_nos": "MP-INV-0001227"},
    ),
    Template(
        name="fee_overdue_final",
        title="Fee overdue: final reminder",
        group="PAYMENTS",
        when="15 days after the due date, if still unpaid.",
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

ALL: list[Template] = list(PAYMENTS)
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
