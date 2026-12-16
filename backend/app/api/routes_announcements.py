"""Announcements on the dashboards (2026-12-16). See
app/services/announcement_service.py."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.models import User
from app.services import announcement_service as A
from app.services.announcement_images import MAX_BYTES, PosterError, SavePoster

router = APIRouter(prefix="/api/announcements", tags=["announcements"])
admin_router = APIRouter(prefix="/api/admin/announcements", tags=["admin-announcements"])
admin_dep = require_roles("SUPER_ADMIN", "ADMIN")


def _Fail(Error: A.AnnouncementError):
    api_error(Error.status, Error.code, Error.message)


@router.get("/current")
def current(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"announcements": A.Current(db, user)}


@router.post("/{announcement_id}/dismiss")
def dismiss(announcement_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        A.Dismiss(db, user, announcement_id)
    except A.AnnouncementError as Error:
        _Fail(Error)
    return {"ok": True}


class AnnouncementBody(BaseModel):
    title: str | None = None
    tagline: str | None = None
    points: list[str] | None = None
    startsOn: date | None = None
    endsOn: date | None = None
    audiences: list[str] | None = None
    showBeforeStart: bool | None = None
    isActive: bool | None = None
    sortOrder: int | None = None


@admin_router.get("")
def admin_list(db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return A.AdminList(db)


@admin_router.post("")
def admin_create(body: AnnouncementBody, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    try:
        Item = A.Create(db, body.model_dump(exclude_unset=True), user)
    except A.AnnouncementError as Error:
        _Fail(Error)
    return {"announcement": A.Payload(Item), **A.AdminList(db)}


@admin_router.patch("/{announcement_id}")
def admin_update(announcement_id: str, body: AnnouncementBody, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    try:
        Item = A.Update(db, announcement_id, body.model_dump(exclude_unset=True), user)
    except A.AnnouncementError as Error:
        db.rollback()
        _Fail(Error)
    return {"announcement": A.Payload(Item), **A.AdminList(db)}


@admin_router.post("/{announcement_id}/poster")
async def admin_poster(announcement_id: str, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    Data = await file.read(MAX_BYTES + 1)  # one byte over the limit is enough to refuse it
    try:
        Image = SavePoster(Data, announcement_id[:8])
    except PosterError as Error:
        api_error(400, "INVALID_FILE", str(Error))
    try:
        Item = A.SetImage(db, announcement_id, Image, user)
    except A.AnnouncementError as Error:
        _Fail(Error)
    return {"announcement": A.Payload(Item), **A.AdminList(db)}


@admin_router.delete("/{announcement_id}")
def admin_delete(announcement_id: str, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    try:
        A.Delete(db, announcement_id, user)
    except A.AnnouncementError as Error:
        _Fail(Error)
    return A.AdminList(db)
