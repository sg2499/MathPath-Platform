"""Festivals and special days (2026-12-25). See app/services/occasion_service.py
(the wish for one person) and occasion_schedule.py (when each one is on)."""
from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.models import User
from app.services import occasion_schedule as S
from app.services import occasion_service as O

router = APIRouter(prefix="/api/occasions", tags=["occasions"])
admin_router = APIRouter(prefix="/api/admin/occasions", tags=["admin-occasions"])
admin_dep = require_roles("SUPER_ADMIN", "ADMIN")


@router.get("/today")
def today(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"occasion": O.ForUser(db, user)}


@router.get("/schedule")
def schedule(db: Session = Depends(get_db)):
    """Open to everyone: the sign-in page is dressed before anyone signs in."""
    return S.PublicSchedule(db)


@router.post("/{key}/seen")
def seen(key: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # a tab left open past midnight has nothing to record; that is not an error
    return {"ok": O.MarkSeen(db, user, key)}


class WishesBody(BaseModel):
    day: dict[str, str] = {}
    after: dict[str, str] = {}


class FestivalBody(BaseModel):
    startsAt: datetime | None = None
    mainFrom: date | None = None
    mainTo: date | None = None
    endsAt: datetime | None = None
    isOn: bool | None = None
    sceneOn: bool | None = None
    wishes: WishesBody | None = None


class SwitchBody(BaseModel):
    isOn: bool


@admin_router.get("")
def admin_list(db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return S.AdminList(db, user)


@admin_router.put("/switch")
def admin_switch(body: SwitchBody, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    S.Switch(db, body.isOn, user)
    return S.AdminList(db, user)


@admin_router.patch("/{key}/{year}")
def admin_update(key: str, year: int, body: FestivalBody, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    try:
        S.Update(db, key, year, body.model_dump(exclude_unset=True), user)
    except S.ScheduleError as Error:
        db.rollback()
        api_error(Error.status, Error.code, Error.message)
    return S.AdminList(db, user)


@admin_router.delete("/{key}/{year}")
def admin_reset(key: str, year: int, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    try:
        S.Reset(db, key, year, user)
    except S.ScheduleError as Error:
        db.rollback()
        api_error(Error.status, Error.code, Error.message)
    return S.AdminList(db, user)
