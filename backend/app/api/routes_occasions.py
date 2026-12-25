"""Festivals and special days (2026-12-25). See app/services/occasion_service.py."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.services import occasion_service as O

router = APIRouter(prefix="/api/occasions", tags=["occasions"])


@router.get("/today")
def today(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"occasion": O.ForUser(db, user)}


@router.post("/{key}/seen")
def seen(key: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # a tab left open past midnight has nothing to record; that is not an error
    return {"ok": O.MarkSeen(db, user, key)}
