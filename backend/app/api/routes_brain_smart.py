"""Brain Smart API (2026-12-11). Plan: `claude/mathpath-brain-smart-implementation-plan-dec11.md`.

Teacher (phase 4): their students' rounds, the answers, and a reset with a
reason; only for the teacher's own students.

Student: the rounds by lesson, the card for a DPS result, one activity's
page, start (scored or practice), autosave, finish and the result. The
student always comes from the session, never from the address. Answer keys
never leave the server; a result (the right answers too) only exists once a
round is marked.
"""
from typing import Any

from fastapi import APIRouter, Depends, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.core.errors import api_error
from app.dependencies import get_current_student, get_current_teacher, require_roles
from app.models import Student, Teacher, User
from app.services.brain_smart import admin, corrections, number_quest, play, practice, reports, teaching, videos

student_router = APIRouter(prefix="/api/student/brain-smart", tags=["student-brain-smart"])
teacher_router = APIRouter(prefix="/api/teacher/brain-smart", tags=["teacher-brain-smart"])
staff_router = APIRouter(prefix="/api/staff/brain-smart", tags=["staff-brain-smart"])
staff_dep = require_roles("SUPER_ADMIN", "ADMIN", "TEACHER")
admin_router = APIRouter(prefix="/api/admin/brain-smart", tags=["admin-brain-smart"])
admin_dep = require_roles("SUPER_ADMIN", "ADMIN")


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


# ---------- admin -----------------------------------------------------------------

class SettingBody(BaseModel):
    levelId: str
    centreId: str | None = None
    enabled: bool | None = None
    extraWatchSeconds: int | None = None
    extraAnswerSeconds: int | None = None
    band: str | None = None  # Master's MM-1 / MM-2 on their own (E4)
    bandEnabled: bool | None = None


class ReviewBody(BaseModel):
    status: str
    note: str | None = None
    itemIds: list[str] | None = None
    version: str | None = None
    band: str | None = None
    lessons: list[int] | None = None


class PreviewCheckBody(BaseModel):
    itemId: str
    responses: dict[str, Any] = {}


@admin_router.get("")
def admin_brain_smart_overview(db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return admin.Overview(db)


@admin_router.put("/settings")
def admin_brain_smart_setting(payload: SettingBody, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return admin.SaveSetting(db, payload.levelId, payload.centreId, payload.enabled, payload.extraWatchSeconds, payload.extraAnswerSeconds, user, payload.band, payload.bandEnabled)


@admin_router.get("/review")
def admin_brain_smart_review_grid(band: str, version: str | None = None, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return admin.ReviewGrid(db, version, band)


@admin_router.get("/review/lesson")
def admin_brain_smart_review_lesson(band: str, lesson: int, version: str | None = None, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return admin.ReviewLesson(db, version, band, lesson)


@admin_router.post("/review")
def admin_brain_smart_review(payload: ReviewBody, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return admin.Review(db, user, payload.status, payload.note, payload.itemIds, payload.version, payload.band, payload.lessons)


class EverythingBody(BaseModel):
    version: str | None = None
    practice: bool = True


@admin_router.get("/review/everything")
def admin_brain_smart_waiting_everywhere(version: str | None = None, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return admin.WaitingEverywhere(db, version)


@admin_router.post("/review/everything")
def admin_brain_smart_approve_everything(payload: EverythingBody, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return admin.ApproveEverything(db, user, payload.version, payload.practice)


@admin_router.get("/preview")
def admin_brain_smart_preview(levelId: str | None = None, lesson: int | None = None, sheet: int | None = None, itemId: str | None = None, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return admin.Preview(db, levelId, lesson, sheet, itemId)


@admin_router.post("/preview/check")
def admin_brain_smart_preview_check(payload: PreviewCheckBody, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return admin.PreviewCheck(db, payload.itemId, payload.responses)


# ---------- Number Quest (phase 6) ------------------------------------------------------

class TapsBody(BaseModel):
    taps: list[dict[str, Any]] = Field(default_factory=list, max_length=600)  # every tap, misses too


@student_router.get("/number-quest")
def student_number_quest(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return number_quest.Overview(db, student)


@student_router.post("/number-quest/start")
def student_number_quest_start(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return number_quest.Start(db, student)


@student_router.post("/number-quest/{run_id}/finish")
def student_number_quest_finish(run_id: str, payload: TapsBody, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return number_quest.Finish(db, student, run_id, payload.taps)


# ---------- practice library (phase 8) ------------------------------------------------

@student_router.get("/practice")
def student_practice_library(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return practice.Library(db, student)


@student_router.get("/practice/{item_code}")
def student_practice_question(item_code: str, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return practice.Question(db, student, item_code)


@student_router.get("/practice/{item_code}/hint")
def student_practice_hint(item_code: str, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return practice.Hint(db, student, item_code)


@student_router.post("/practice/{item_code}/check")
def student_practice_check(item_code: str, payload: ResponsesBody, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return practice.Check(db, student, item_code, payload.responses)


class PracticeReviewBody(BaseModel):
    status: str
    note: str | None = None
    itemIds: list[str] | None = None
    version: str | None = None
    band: str | None = None


@admin_router.get("/practice")
def admin_practice_list(band: str, version: str | None = None, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return practice.ReviewList(db, version, band)


@admin_router.post("/practice/review")
def admin_practice_review(payload: PracticeReviewBody, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return practice.Review(db, user, payload.status, payload.note, payload.itemIds, payload.version, payload.band)


# ---------- admin: corrections, withdrawals, rounds (phase 6) ------------------------------

class ResetBody(BaseModel):
    reason: str = ""


class CorrectBody(BaseModel):
    answers: dict[str, Any] = {}
    feedback: str | None = None
    reason: str = ""


class ReasonBody(BaseModel):
    reason: str = ""


@admin_router.get("/items/{item_id}/impact")
def admin_brain_smart_item_impact(item_id: str, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return {**corrections.Impact(db, item_id), "history": corrections.History(db, item_id)}


@admin_router.post("/items/{item_id}/correct")
def admin_brain_smart_item_correct(item_id: str, payload: CorrectBody, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return corrections.Correct(db, user, item_id, payload.answers, payload.feedback, payload.reason)


@admin_router.post("/items/{item_id}/withdraw")
def admin_brain_smart_item_withdraw(item_id: str, payload: ReasonBody, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return corrections.Withdraw(db, user, item_id, payload.reason)


def _AssignmentStudent(db: Session, assignment_id: str) -> Student:
    from app.models.brain_smart import BrainSmartAssignment

    Row = db.get(BrainSmartAssignment, assignment_id)
    if Row is None:
        api_error(404, "BRAIN_SMART_NOT_FOUND", "This Brain Smart activity was not found.")
    return db.get(Student, Row.student_id)


@admin_router.get("/rounds/{assignment_id}")
def admin_brain_smart_round(assignment_id: str, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return teaching.RoundDetail(db, _AssignmentStudent(db, assignment_id), assignment_id)


@admin_router.post("/rounds/{assignment_id}/reset")
def admin_brain_smart_reset(assignment_id: str, payload: ResetBody, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return teaching.Reset(db, user, _AssignmentStudent(db, assignment_id), assignment_id, payload.reason)


# ---------- staff: the pack's videos (phase 6) --------------------------------------------

def _Video(Path_):
    if Path_ is None:
        api_error(404, "BRAIN_SMART_VIDEO_NOT_FOUND", "There is no video for this activity.")
    return FileResponse(Path_, media_type="video/mp4", headers={"Cache-Control": "private, max-age=86400"})


@staff_router.get("/videos")
def staff_brain_smart_videos(db: Session = Depends(get_db), user: User = Depends(staff_dep)):
    return videos.Titled(db, videos.Library())


@staff_router.get("/videos/number-quest")
def staff_brain_smart_quest_video(user: User = Depends(staff_dep)):
    return _Video(videos.Quest())


@staff_router.get("/videos/{band}/{lesson}/{sheet}")
def staff_brain_smart_video(band: str, lesson: int, sheet: int, user: User = Depends(staff_dep)):
    return _Video(videos.Clip(band, lesson, sheet))


# ---------- admin results report (phase 5) ---------------------------------------------

def _ReportArgs(centreId, levelId, band, teacherId, q, lesson, start, end, status):
    return dict(CentreId=centreId or None, LevelId=levelId or None, Band=band or None, TeacherId=teacherId or None, Search=q, Lesson=lesson, Start=start, End=end, Status=status)


@admin_router.get("/report/options")
def admin_brain_smart_report_options(db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    return reports.Options(db)


@admin_router.get("/report")
def admin_brain_smart_report(
    centreId: str | None = None, levelId: str | None = None, band: str | None = None, teacherId: str | None = None, q: str | None = None,
    lesson: int | None = None, start: str | None = None, end: str | None = None, status: str | None = None,
    db: Session = Depends(get_db), user: User = Depends(admin_dep),
):
    return reports.Report(db, **_ReportArgs(centreId, levelId, band, teacherId, q, lesson, start, end, status))


@admin_router.get("/report/export")
def admin_brain_smart_report_export(
    centreId: str | None = None, levelId: str | None = None, band: str | None = None, teacherId: str | None = None, q: str | None = None,
    lesson: int | None = None, start: str | None = None, end: str | None = None, status: str | None = None,
    db: Session = Depends(get_db), user: User = Depends(admin_dep),
):
    Data = reports.Report(db, **_ReportArgs(centreId, levelId, band, teacherId, q, lesson, start, end, status), Limit=reports.EXCEL_LIMIT)
    return Response(
        content=reports.BuildWorkbook(Data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="MathPath Brain Smart Results.xlsx"', "Cache-Control": "no-store"},
    )


@admin_router.get("/register/export")
def admin_brain_smart_register_export(version: str | None = None, db: Session = Depends(get_db), user: User = Depends(admin_dep)):
    """The review register: every activity and practice question of a content
    version with its answer and its review (who, when, note)."""
    return Response(
        content=reports.BuildRegister(db, version),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="MathPath Brain Smart Review Register.xlsx"', "Cache-Control": "no-store"},
    )


# ---------- teacher -----------------------------------------------------------------

def _OwnStudent(db: Session, teacher: Teacher, student_id: str) -> Student:
    """One of this teacher's students (demo accounts too, so a link to one
    still opens), or 404."""
    from app.api.routes_teacher import own_students_query

    Row = own_students_query(db, teacher, include_demo=True).filter(Student.id == student_id).first()
    if Row is None:
        api_error(404, "STUDENT_NOT_FOUND", "This student is not one of yours.")
    return Row


def _OwnAssignmentStudent(db: Session, teacher: Teacher, assignment_id: str) -> Student:
    from app.models.brain_smart import BrainSmartAssignment

    Row = db.get(BrainSmartAssignment, assignment_id)
    if Row is None:
        api_error(404, "BRAIN_SMART_NOT_FOUND", "This Brain Smart activity was not found.")
    return _OwnStudent(db, teacher, Row.student_id)


@teacher_router.get("")
def teacher_brain_smart_students(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    from app.api.routes_teacher import own_students_query

    Students = own_students_query(db, teacher).filter(Student.is_active.is_(True)).order_by(Student.student_code.asc()).all()
    return {"students": teaching.StudentList(db, Students)}


@teacher_router.get("/students/{student_id}")
def teacher_brain_smart_student(student_id: str, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    return teaching.StudentDetail(db, _OwnStudent(db, teacher, student_id))


@teacher_router.get("/rounds/{assignment_id}")
def teacher_brain_smart_round(assignment_id: str, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    return teaching.RoundDetail(db, _OwnAssignmentStudent(db, teacher, assignment_id), assignment_id)


@teacher_router.post("/rounds/{assignment_id}/reset")
def teacher_brain_smart_reset(assignment_id: str, payload: ResetBody, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    StudentItem = _OwnAssignmentStudent(db, teacher, assignment_id)
    return teaching.Reset(db, db.get(User, teacher.user_id), StudentItem, assignment_id, payload.reason)
