"""Brain Smart API (2026-12-11). Plan: `claude/mathpath-brain-smart-implementation-plan-dec11.md`.

Student: the rounds by lesson, the card for a DPS result, one activity's
page, start (scored or practice), autosave, finish and the result. The
student always comes from the session, never from the address. Answer keys
never leave the server; a result (the right answers too) only exists once a
round is marked.
"""
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_student
from app.models import Student
from app.services.brain_smart import play

student_router = APIRouter(prefix="/api/student/brain-smart", tags=["student-brain-smart"])


class StartBody(BaseModel):
    kind: str = "SCORED"


class ResponsesBody(BaseModel):
    responses: dict[str, Any] = {}


class FinishBody(BaseModel):
    responses: dict[str, Any] | None = None


@student_router.get("/lessons")
def student_brain_smart_lessons(lessonId: str | None = None, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return {"lessons": play.LessonRounds(db, student, [lessonId] if lessonId else None)}


@student_router.get("/dps/{dps_id}")
def student_brain_smart_dps_card(dps_id: str, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return play.CardForDps(db, student, dps_id)


@student_router.get("/after-attempt/{attempt_id}")
def student_brain_smart_after_attempt(attempt_id: str, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    """The card on a DPS result page: the Brain Smart round that DPS unlocked."""
    return play.CardForAttempt(db, student, attempt_id)


@student_router.get("/activities/{assignment_id}")
def student_brain_smart_activity(assignment_id: str, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return play.ActivityPayload(db, student, assignment_id)


@student_router.post("/activities/{assignment_id}/start")
def student_brain_smart_start(assignment_id: str, payload: StartBody, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return play.Start(db, student, assignment_id, payload.kind)


@student_router.put("/rounds/{attempt_id}/responses")
def student_brain_smart_save(attempt_id: str, payload: ResponsesBody, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return play.SaveResponses(db, student, attempt_id, payload.responses)


@student_router.post("/rounds/{attempt_id}/finish")
def student_brain_smart_finish(attempt_id: str, payload: FinishBody, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return play.Finish(db, student, attempt_id, payload.responses)


@student_router.get("/rounds/{attempt_id}/result")
def student_brain_smart_result(attempt_id: str, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return play.Result(db, student, attempt_id)
