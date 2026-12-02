"""The WhatsApp business profile (2026-12-02).

Shailesh: "the messages that are being sent ... needs to have the profile dp
as the mathpath logo", and parents should know replies are not read. The
picture and the About line are what a parent sees when they tap the MathPath
name; a reply still gets the automatic answer (webhook.py) with the centre
number.

WhatsApp Settings > Business Profile shows what Meta has now, and can:
  * set the MathPath logo as the picture: a square copy of
    frontend/public/mathpath-logo.png on white, so the round crop keeps all
    of it;
  * save the About line, address, email and website.
"""
from __future__ import annotations

import re
from io import BytesIO
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import PaymentBusinessProfile, User
from app.services.payments.audit import WritePaymentAudit
from app.services.whatsapp import client as wa_client
from app.services.whatsapp import outbox

MAX_ABOUT = 139
MAX_ADDRESS = 256
MAX_EMAIL = 128
SQUARE = 640


def DefaultAbout(Db: Session) -> str:
    Phone = outbox.CentrePhone(outbox.GetSettings(Db))
    return f"Automatic updates from MathPath. Replies here are not read. For any queries, call {Phone}."[:MAX_ABOUT]


def _Suggested(Db: Session) -> dict[str, str]:
    Business = Db.get(PaymentBusinessProfile, "default")
    return {
        "about": DefaultAbout(Db),
        "address": ((Business.registered_address if Business else "") or "")[:MAX_ADDRESS],
        "email": ((Business.email if Business else "") or "")[:MAX_EMAIL],
        "website": "",
    }


def _Client(Client: wa_client.Client | None) -> wa_client.Client:
    if not wa_client.KeysReady():
        api_error(409, "KEYS_MISSING", "The WhatsApp keys are not on the server yet.")
    return Client or wa_client.GetClient()


def _Shape(Remote: dict) -> dict[str, Any]:
    Websites = Remote.get("websites") or []
    return {
        "pictureUrl": Remote.get("profile_picture_url") or None,
        "about": Remote.get("about") or "",
        "address": Remote.get("address") or "",
        "email": Remote.get("email") or "",
        "website": Websites[0] if Websites else "",
    }


def ProfilePayload(Db: Session, *, Client: wa_client.Client | None = None) -> dict[str, Any]:
    Suggested = _Suggested(Db)
    if not wa_client.KeysReady():
        return {"ready": False, "profile": None, "suggested": Suggested, "error": "The WhatsApp keys are not on the server yet."}
    try:
        Remote = (Client or wa_client.GetClient()).GetBusinessProfile()
    except wa_client.WhatsAppError as Exc:
        return {"ready": True, "profile": None, "suggested": Suggested, "error": f"Meta could not show the profile: {Exc}"}
    return {"ready": True, "profile": _Shape(Remote), "suggested": Suggested, "error": None}


def SquareLogo() -> bytes:
    """The MathPath logo centred on a white square, small enough that
    WhatsApp's round crop never cuts it."""
    from PIL import Image

    from app.services.payments.invoice_pdf import LOGO_PATH

    if not LOGO_PATH:
        api_error(500, "LOGO_MISSING", "The MathPath logo file was not found on the server.")
    Logo = Image.open(LOGO_PATH).convert("RGBA")
    Width = int(SQUARE * 0.84)
    Height = max(1, round(Logo.height * Width / Logo.width))
    Logo = Logo.resize((Width, Height), Image.LANCZOS)
    Canvas = Image.new("RGB", (SQUARE, SQUARE), "white")
    Canvas.paste(Logo, ((SQUARE - Width) // 2, (SQUARE - Height) // 2), Logo)
    Buffer = BytesIO()
    Canvas.save(Buffer, format="PNG", optimize=True)
    return Buffer.getvalue()


def UseLogo(Db: Session, *, Actor: User | None, Client: wa_client.Client | None = None) -> dict[str, Any]:
    Client_ = _Client(Client)
    try:
        Handle = Client_.UploadProfilePicture(SquareLogo(), "mathpath-logo.png", "image/png")
        if not Handle:
            api_error(502, "META_UPLOAD_FAILED", "Meta did not accept the picture. Try again in a minute.")
        Client_.UpdateBusinessProfile({"profile_picture_handle": Handle})
    except wa_client.WhatsAppError as Exc:
        api_error(502, "META_ERROR", f"Meta refused the picture: {Exc}")
    WritePaymentAudit(Db, EntityType="WHATSAPP_PROFILE", EntityId="picture", Action="UPDATE", Actor=Actor, After={"picture": "MathPath logo"})
    Db.commit()
    return ProfilePayload(Db, Client=Client_)


def SaveProfile(Db: Session, *, Fields: dict[str, Any], Actor: User | None, Client: wa_client.Client | None = None) -> dict[str, Any]:
    About = re.sub(r"\s+", " ", str(Fields.get("about") or "")).strip()
    Address = re.sub(r"\s+", " ", str(Fields.get("address") or "")).strip()
    Email = str(Fields.get("email") or "").strip()
    Website = str(Fields.get("website") or "").strip()
    if not About:
        api_error(422, "ABOUT_REQUIRED", "Write the About line parents see.")
    if len(About) > MAX_ABOUT:
        api_error(422, "ABOUT_TOO_LONG", f"Keep the About line to {MAX_ABOUT} characters.")
    if len(Address) > MAX_ADDRESS:
        api_error(422, "ADDRESS_TOO_LONG", f"Keep the address to {MAX_ADDRESS} characters.")
    if Email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", Email):
        api_error(422, "EMAIL_INVALID", "The email address looks wrong.")
    if Website and not re.fullmatch(r"https?://\S+\.\S+", Website):
        api_error(422, "WEBSITE_INVALID", "Write the website in full, starting with https://")
    Update: dict[str, Any] = {"about": About, "address": Address, "email": Email, "vertical": "EDU"}
    if Website:
        Update["websites"] = [Website]
    Client_ = _Client(Client)
    try:
        Client_.UpdateBusinessProfile(Update)
    except wa_client.WhatsAppError as Exc:
        api_error(502, "META_ERROR", f"Meta refused the profile: {Exc}")
    WritePaymentAudit(Db, EntityType="WHATSAPP_PROFILE", EntityId="details", Action="UPDATE", Actor=Actor,
                      After={"about": About, "address": Address, "email": Email, "website": Website})
    Db.commit()
    return ProfilePayload(Db, Client=Client_)
