"""WhatsApp parent updates (2026-11-29, WhatsApp Release 1).

  * GET/POST /api/whatsapp/webhook -- Meta's webhook, no login. POST is
    trusted only with a valid X-Hub-Signature-256 from the app secret.
  * /api/admin/payments/whatsapp/... -- the admin pages (SUPER_ADMIN /
    ADMIN, like the rest of Payments).
"""
# No "from __future__ import annotations": FastAPI must see the bodies.
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.routes_admin_payments import admin_dep
from app.database import get_db
from app.models import User
from app.services.whatsapp import admin as wa_admin
from app.services.whatsapp import template_admin as wa_template_admin
from app.services.whatsapp import webhook as wa_webhook

public_router = APIRouter(tags=["whatsapp-webhook"])
router = APIRouter(prefix="/api/admin/payments/whatsapp", tags=["admin-whatsapp"])

MAX_WEBHOOK_BYTES = 512 * 1024


@public_router.get("/api/whatsapp/webhook")
def whatsapp_webhook_verify(request: Request):
    Params = request.query_params
    Challenge = wa_webhook.VerifySubscription(Params.get("hub.mode"), Params.get("hub.verify_token"), Params.get("hub.challenge"))
    if Challenge is None:
        return PlainTextResponse("Forbidden", status_code=403)
    return PlainTextResponse(Challenge)


@public_router.post("/api/whatsapp/webhook")
async def whatsapp_webhook(request: Request, db: Session = Depends(get_db)):
    Body = await request.body()
    if len(Body) > MAX_WEBHOOK_BYTES:
        return JSONResponse(status_code=413, content={"status": "too_large"})
    Status, Content = await run_in_threadpool(wa_webhook.HandleEvent, db, Body, request.headers.get("x-hub-signature-256"))
    return JSONResponse(status_code=Status, content=Content)


class SettingsRequest(BaseModel):
    enabled: bool | None = None
    testMode: bool | None = None
    testNumbers: list[str] | str | None = None
    templateSwitches: dict[str, bool] | None = None
    quietStart: str | None = None
    quietEnd: str | None = None
    centrePhone: str | None = None
    dailyRecipientLimit: int | None = None
    mockBenchmarkPercent: int | None = None
    ratePerMessage: str | float | None = None
    marketingRatePerMessage: str | float | None = None


class SubmitRequest(BaseModel):
    names: list[str] | None = None


class ConsentRequest(BaseModel):
    numberIds: list[str] = Field(default_factory=list)
    consent: bool


class StopRequest(BaseModel):
    stopped: bool


class TestSendRequest(BaseModel):
    template: str
    to: str


class EditTemplateRequest(BaseModel):
    body: str
    footer: str | None = None
    buttonText: str | None = None
    examples: dict[str, str] | None = None


class NewTemplateRequest(BaseModel):
    title: str
    category: str
    body: str
    footer: str | None = None
    examples: dict[str, str] | None = None


class SendRequest(BaseModel):
    audience: dict[str, Any]
    values: dict[str, str] | None = None
    requestId: str | None = None


@router.get("/settings")
def admin_whatsapp_settings(db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.SettingsPayload(db)


@router.patch("/settings")
def admin_whatsapp_update_settings(payload: SettingsRequest, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.UpdateSettings(db, Fields=payload.model_dump(exclude_unset=True), Actor=user)


@router.get("/templates")
def admin_whatsapp_templates(db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.TemplatesPayload(db)


@router.post("/templates/submit")
def admin_whatsapp_submit_templates(payload: SubmitRequest, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.SubmitTemplates(db, Names=payload.names, Actor=user)


@router.post("/templates/sync")
def admin_whatsapp_sync_templates(db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.SyncTemplates(db)


@router.get("/messages")
def admin_whatsapp_messages(
    category: str | None = None, status: str | None = None, period: str | None = None, template: str | None = None,
    studentId: str | None = None, q: str | None = None,
    page: int = 1, pageSize: int = 25, db: Session = Depends(get_db), user: User = Depends(admin_dep),
):
    Filters: dict[str, Any] = {"category": category, "status": status, "period": period, "template": template, "studentId": studentId, "q": q}
    return wa_admin.MessageLog(db, Filters=Filters, Page=page, PageSize=pageSize)


class RetryRequest(BaseModel):
    messageIds: list[str] | None = None
    # Every failed message matching the Message Log's filters ("Select all").
    filters: dict[str, Any] | None = None
    preview: bool = False


@router.get("/replies")
def admin_whatsapp_replies(period: str = "month", q: str | None = None, studentId: str | None = None, page: int = 1, pageSize: int = 25,
                           db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.Replies(db, Filters={"period": period, "q": q, "studentId": studentId}, Page=page, PageSize=pageSize)


class WithdrawRequest(BaseModel):
    eventKey: str
    reason: str | None = None


@router.post("/messages/withdraw")
def admin_whatsapp_withdraw(payload: WithdrawRequest, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.WithdrawWaiting(db, EventKey=payload.eventKey, Reason=payload.reason, Actor=user)


@router.post("/messages/retry")
def admin_whatsapp_retry_many(payload: RetryRequest, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    Filters = None if payload.messageIds else {Key: payload.filters.get(Key) for Key in ("category", "period", "template", "studentId", "q")} if payload.filters is not None else None
    return wa_admin.RetryMessages(db, MessageIds=payload.messageIds, Filters=Filters, Preview=payload.preview, Actor=user)


@router.post("/messages/{message_id}/retry")
def admin_whatsapp_retry(message_id: str, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.RetryMessage(db, MessageId=message_id, Actor=user)


@router.get("/numbers")
def admin_whatsapp_numbers(problem: str | None = None, q: str | None = None, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.NumbersPayload(db, Filters={"problem": problem, "q": q})


@router.post("/numbers/consent")
def admin_whatsapp_consent(payload: ConsentRequest, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.SetConsent(db, NumberIds=payload.numberIds, Consent=payload.consent, Actor=user)


@router.post("/numbers/{number_id}/recheck")
def admin_whatsapp_recheck(number_id: str, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.RecheckNumber(db, NumberId=number_id, Actor=user)


@router.post("/numbers/{number_id}/stop")
def admin_whatsapp_stop(number_id: str, payload: StopRequest, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.SetStopped(db, NumberId=number_id, Stopped=payload.stopped, Actor=user)


@router.get("/students/{student_id}")
def admin_whatsapp_student(student_id: str, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.StudentWhatsApp(db, StudentId=student_id)


@router.post("/test-send")
def admin_whatsapp_test_send(payload: TestSendRequest, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_admin.SendTest(db, TemplateName=payload.template, To=payload.to, Actor=user)


# 2026-12-02: the business profile parents see (picture, About, address).

class ProfileRequest(BaseModel):
    about: str
    address: str | None = None
    email: str | None = None
    website: str | None = None


@router.get("/profile")
def admin_whatsapp_profile(db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    from app.services.whatsapp import profile as wa_profile

    return wa_profile.ProfilePayload(db)


@router.post("/profile")
def admin_whatsapp_save_profile(payload: ProfileRequest, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    from app.services.whatsapp import profile as wa_profile

    return wa_profile.SaveProfile(db, Fields=payload.model_dump(), Actor=user)


@router.post("/profile/logo")
def admin_whatsapp_profile_logo(db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    from app.services.whatsapp import profile as wa_profile

    return wa_profile.UseLogo(db, Actor=user)


# 2026-11-30: editing templates and making new ones on the platform.

@router.post("/templates/custom")
def admin_whatsapp_new_template(payload: NewTemplateRequest, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_template_admin.CreateTemplate(db, Title=payload.title, Category=payload.category, Body=payload.body, Footer=payload.footer,
                                            Examples=payload.examples, Actor=user)


@router.post("/templates/{name}/edit")
def admin_whatsapp_edit_template(name: str, payload: EditTemplateRequest, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_template_admin.EditTemplate(db, Name=name, Body=payload.body, Footer=payload.footer, ButtonText=payload.buttonText,
                                          Examples=payload.examples, Actor=user)


@router.post("/templates/{name}/reset")
def admin_whatsapp_reset_template(name: str, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_template_admin.ResetTemplate(db, Name=name, Actor=user)


@router.post("/templates/{name}/delete")
def admin_whatsapp_delete_template(name: str, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_template_admin.DeleteTemplate(db, Name=name, Actor=user)


@router.get("/audience")
def admin_whatsapp_audience(db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_template_admin.AudienceOptions(db)


@router.post("/templates/{name}/send-preview")
def admin_whatsapp_send_preview(name: str, payload: SendRequest, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_template_admin.SendPreview(db, Name=name, Audience=payload.audience, Values=payload.values)


@router.post("/templates/{name}/send")
def admin_whatsapp_send(name: str, payload: SendRequest, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_template_admin.SendCustom(db, Name=name, Audience=payload.audience, Values=payload.values, RequestId=payload.requestId, Actor=user)


@router.get("/broadcasts")
def admin_whatsapp_broadcasts(db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return wa_template_admin.ListBroadcasts(db)
