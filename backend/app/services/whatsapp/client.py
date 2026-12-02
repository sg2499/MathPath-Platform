"""Meta WhatsApp Cloud API: the few calls this site makes (2026-11-29,
WhatsApp Release 1).

The keys come from backend/.env on the server:
  WHATSAPP_ACCESS_TOKEN          the MathPathServer system user's token
  WHATSAPP_APP_SECRET            signs Meta's webhook calls
  WHATSAPP_APP_ID                for uploading the sample PDF of document templates
  WHATSAPP_PHONE_NUMBER_ID       the sending number (+91 89810 13400)
  WHATSAPP_BUSINESS_ACCOUNT_ID   the WhatsApp account that owns the templates
  WHATSAPP_WEBHOOK_VERIFY_TOKEN  the phrase Meta echoes when the webhook is set up

Tests replace the client with SetClient(FakeClient()), so no test ever
reaches Meta.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
from typing import Any, Protocol

import httpx

from app.core import config

logger = logging.getLogger(__name__)

GRAPH_VERSION = "v23.0"
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_VERSION}"
TIMEOUT_SECONDS = 20.0

# Meta error codes after which sending the same message again cannot help.
PERMANENT_ERRORS = {
    "100",     # invalid parameter
    "131008",  # required parameter missing
    "131009",  # parameter value invalid
    "131021",  # recipient is the sender
    "131026",  # message undeliverable: the number is not on WhatsApp
    "131045",  # incorrect certificate / number not registered
    "131051",  # unsupported message type
    "131052",  # media download error
    "131053",  # media upload error
    "132000",  # template parameter count mismatch
    "132001",  # template does not exist (or not approved in this language)
    "132005",  # template text too long after filling
    "132007",  # template format policy
    "132012",  # template parameter format mismatch
    "132015",  # template paused
    "132016",  # template disabled
    "133010",  # phone number not registered
    "368",     # blocked for policy
}
NOT_ON_WHATSAPP = "131026"


class WhatsAppError(Exception):
    def __init__(self, Message: str, *, Code: str | None = None, Status: int | None = None):
        super().__init__(Message)
        self.code = Code
        self.status = Status

    @property
    def permanent(self) -> bool:
        return (self.code or "") in PERMANENT_ERRORS


def KeysReady() -> bool:
    return bool(config.WHATSAPP_ACCESS_TOKEN and config.WHATSAPP_PHONE_NUMBER_ID and config.WHATSAPP_BUSINESS_ACCOUNT_ID)


def KeyStatus() -> dict[str, bool]:
    """Which settings are present on the server (never their values)."""
    return {
        "accessToken": bool(config.WHATSAPP_ACCESS_TOKEN),
        "appSecret": bool(config.WHATSAPP_APP_SECRET),
        "appId": bool(config.WHATSAPP_APP_ID),
        "phoneNumberId": bool(config.WHATSAPP_PHONE_NUMBER_ID),
        "businessAccountId": bool(config.WHATSAPP_BUSINESS_ACCOUNT_ID),
        "webhookVerifyToken": bool(config.WHATSAPP_WEBHOOK_VERIFY_TOKEN),
    }


def WebhookSignatureIsValid(Body: bytes, Header: str | None, *, Secret: str | None = None) -> bool:
    """Meta signs each webhook call: X-Hub-Signature-256 = "sha256=" +
    HMAC-SHA256 of the raw body with the app secret."""
    Key = (Secret if Secret is not None else config.WHATSAPP_APP_SECRET) or ""
    if not Key or not Header or not Header.startswith("sha256="):
        return False
    Expected = hmac.new(Key.encode("utf-8"), Body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(Expected, Header[len("sha256="):].strip())


def ErrorText(Error: dict) -> str:
    """Meta's own reason, in words a person can act on. Meta puts it in
    error_user_title / error_user_msg (e.g. "Leading or Trailing Params Not
    Allowed: Variables can't be at the start or end of the template."), or
    in error_data.details; the plain "message" ("Invalid parameter") is
    only the fallback."""
    Title = str(Error.get("error_user_title") or "").strip()
    Message = str(Error.get("error_user_msg") or "").strip()
    Details = str((Error.get("error_data") or {}).get("details") or "").strip() if isinstance(Error.get("error_data"), dict) else ""
    Parts = [Part for Part in (Title, Message or Details) if Part]
    Text = ": ".join(Parts) if Parts else str(Error.get("message") or "").strip()
    Subcode = Error.get("error_subcode")
    return f"{Text} (subcode {Subcode})" if Text and Subcode else Text


class Client(Protocol):
    def SendTemplate(self, To: str, Name: str, Language: str, Components: list[dict]) -> str: ...
    def SendText(self, To: str, Body: str) -> str: ...
    def UploadMedia(self, Content: bytes, FileName: str, MimeType: str) -> str: ...
    def UploadSampleForTemplate(self, Content: bytes, FileName: str, MimeType: str) -> str: ...
    def CreateTemplate(self, Definition: dict) -> dict: ...
    def EditTemplate(self, MetaId: str, Components: list[dict]) -> dict: ...
    def DeleteTemplate(self, Name: str, MetaId: str | None) -> dict: ...
    def ListTemplates(self) -> list[dict]: ...
    def GetBusinessProfile(self) -> dict: ...
    def UpdateBusinessProfile(self, Fields: dict) -> dict: ...
    def UploadProfilePicture(self, Content: bytes, FileName: str, MimeType: str) -> str: ...


class MetaClient:
    def _Headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {config.WHATSAPP_ACCESS_TOKEN}"}

    def _Raise(self, Response: httpx.Response) -> None:
        try:
            Error = (Response.json() or {}).get("error") or {}
        except ValueError:
            Error = {}
        Code = str(Error.get("code") or "") or None
        raise WhatsAppError(ErrorText(Error) or Response.text[:300], Code=Code, Status=Response.status_code)

    def _Post(self, Path: str, **Kwargs: Any) -> dict:
        try:
            Response = httpx.post(f"{GRAPH_BASE}/{Path}", headers=self._Headers(), timeout=TIMEOUT_SECONDS, **Kwargs)
        except httpx.HTTPError as Exc:
            raise WhatsAppError(f"Meta could not be reached: {Exc.__class__.__name__}") from Exc
        if Response.status_code >= 400:
            self._Raise(Response)
        return Response.json()

    def _Get(self, Path: str, Params: dict | None = None) -> dict:
        try:
            Response = httpx.get(f"{GRAPH_BASE}/{Path}", headers=self._Headers(), params=Params, timeout=TIMEOUT_SECONDS)
        except httpx.HTTPError as Exc:
            raise WhatsAppError(f"Meta could not be reached: {Exc.__class__.__name__}") from Exc
        if Response.status_code >= 400:
            self._Raise(Response)
        return Response.json()

    def SendTemplate(self, To: str, Name: str, Language: str, Components: list[dict]) -> str:
        Body = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": To.lstrip("+"),
            "type": "template",
            "template": {"name": Name, "language": {"code": Language}, "components": Components},
        }
        Result = self._Post(f"{config.WHATSAPP_PHONE_NUMBER_ID}/messages", json=Body)
        return str(((Result.get("messages") or [{}])[0]).get("id") or "")

    def SendText(self, To: str, Body: str) -> str:
        Payload = {"messaging_product": "whatsapp", "to": To.lstrip("+"), "type": "text", "text": {"body": Body}}
        Result = self._Post(f"{config.WHATSAPP_PHONE_NUMBER_ID}/messages", json=Payload)
        return str(((Result.get("messages") or [{}])[0]).get("id") or "")

    def UploadMedia(self, Content: bytes, FileName: str, MimeType: str) -> str:
        Result = self._Post(
            f"{config.WHATSAPP_PHONE_NUMBER_ID}/media",
            data={"messaging_product": "whatsapp", "type": MimeType},
            files={"file": (FileName, Content, MimeType)},
        )
        return str(Result.get("id") or "")

    def UploadSampleForTemplate(self, Content: bytes, FileName: str, MimeType: str) -> str:
        """Meta reviews a document template with a sample file, uploaded
        through the app's resumable upload; returns the file handle."""
        Session_ = self._Post(f"{config.WHATSAPP_APP_ID}/uploads", params={"file_name": FileName, "file_length": len(Content), "file_type": MimeType})
        SessionId = str(Session_.get("id") or "")
        try:
            Response = httpx.post(
                f"{GRAPH_BASE}/{SessionId}",
                headers={"Authorization": f"OAuth {config.WHATSAPP_ACCESS_TOKEN}", "file_offset": "0"},
                content=Content,
                timeout=TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as Exc:
            raise WhatsAppError(f"Meta could not be reached: {Exc.__class__.__name__}") from Exc
        if Response.status_code >= 400:
            self._Raise(Response)
        return str(Response.json().get("h") or "")

    def UploadProfilePicture(self, Content: bytes, FileName: str, MimeType: str) -> str:
        """The profile picture goes up the same resumable way as a template
        sample; the handle is then given to the business profile."""
        return self.UploadSampleForTemplate(Content, FileName, MimeType)

    def GetBusinessProfile(self) -> dict:
        Result = self._Get(f"{config.WHATSAPP_PHONE_NUMBER_ID}/whatsapp_business_profile",
                           {"fields": "about,address,description,email,profile_picture_url,websites,vertical"})
        return ((Result.get("data") or [{}])[0]) or {}

    def UpdateBusinessProfile(self, Fields: dict) -> dict:
        return self._Post(f"{config.WHATSAPP_PHONE_NUMBER_ID}/whatsapp_business_profile", json={"messaging_product": "whatsapp", **Fields})

    def CreateTemplate(self, Definition: dict) -> dict:
        return self._Post(f"{config.WHATSAPP_BUSINESS_ACCOUNT_ID}/message_templates", json=Definition)

    def EditTemplate(self, MetaId: str, Components: list[dict]) -> dict:
        """Meta replaces the template's wording and reviews it again. An
        approved template may be edited once a day and 10 times in 30
        days; its name, language and category stay as they are."""
        return self._Post(str(MetaId), json={"components": Components})

    def DeleteTemplate(self, Name: str, MetaId: str | None) -> dict:
        Params = {"name": Name, **({"hsm_id": MetaId} if MetaId else {})}
        try:
            Response = httpx.delete(f"{GRAPH_BASE}/{config.WHATSAPP_BUSINESS_ACCOUNT_ID}/message_templates", headers=self._Headers(), params=Params, timeout=TIMEOUT_SECONDS)
        except httpx.HTTPError as Exc:
            raise WhatsAppError(f"Meta could not be reached: {Exc.__class__.__name__}") from Exc
        if Response.status_code >= 400:
            self._Raise(Response)
        return Response.json()

    def ListTemplates(self) -> list[dict]:
        Rows: list[dict] = []
        Params: dict | None = {"fields": "id,name,status,category,language,rejected_reason,components", "limit": 100}
        Path = f"{config.WHATSAPP_BUSINESS_ACCOUNT_ID}/message_templates"
        for _ in range(10):
            Page = self._Get(Path, Params)
            Rows.extend(Page.get("data") or [])
            After = ((Page.get("paging") or {}).get("cursors") or {}).get("after")
            if not After or not (Page.get("paging") or {}).get("next"):
                break
            Params = {**(Params or {}), "after": After}
        return Rows


_CLIENT: Client | None = None


def GetClient() -> Client:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = MetaClient()
    return _CLIENT


def SetClient(Value: Client | None) -> None:
    """Tests install a fake; None restores the real client."""
    global _CLIENT
    _CLIENT = Value
