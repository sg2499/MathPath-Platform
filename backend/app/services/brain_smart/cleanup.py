"""Brain Smart rows when a student or a staff account is deleted for good.

The admin delete routes clean up by hand, in dependency order, because
foreign keys on PostgreSQL block a delete that leaves rows pointing at it
(routes_admin.delete_student_route). These do the same for Brain Smart.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.brain_smart import (
    BrainSmartAssignment,
    BrainSmartAttempt,
    BrainSmartAudit,
    BrainSmartBonusRun,
    BrainSmartItem,
    BrainSmartPracticeAnswer,
    BrainSmartPracticeItem,
    BrainSmartSetting,
)


def DeleteStudent(Db: Session, StudentId: str) -> None:
    """A student's activities, rounds and Number Quest runs. Audit rows
    stay, without the links to what was deleted."""
    AssignmentIds = [Row[0] for Row in Db.query(BrainSmartAssignment.id).filter(BrainSmartAssignment.student_id == StudentId).all()]
    for Start in range(0, len(AssignmentIds), 500):
        Chunk = AssignmentIds[Start:Start + 500]
        Db.query(BrainSmartAudit).filter(BrainSmartAudit.assignment_id.in_(Chunk)).update({"assignment_id": None, "attempt_id": None}, synchronize_session=False)
    Db.query(BrainSmartAttempt).filter(BrainSmartAttempt.student_id == StudentId).update({"replaces_attempt_id": None}, synchronize_session=False)
    Db.query(BrainSmartAttempt).filter(BrainSmartAttempt.student_id == StudentId).delete(synchronize_session=False)
    Db.query(BrainSmartAssignment).filter(BrainSmartAssignment.student_id == StudentId).delete(synchronize_session=False)
    Db.query(BrainSmartBonusRun).filter(BrainSmartBonusRun.student_id == StudentId).delete(synchronize_session=False)
    Db.query(BrainSmartPracticeAnswer).filter(BrainSmartPracticeAnswer.student_id == StudentId).delete(synchronize_session=False)


def ForgetUser(Db: Session, UserId: str) -> None:
    """A staff account being deleted: its resets, reviews and switches stay,
    without the name."""
    Db.query(BrainSmartAudit).filter(BrainSmartAudit.actor_user_id == UserId).update({"actor_user_id": None}, synchronize_session=False)
    Db.query(BrainSmartItem).filter(BrainSmartItem.reviewed_by_user_id == UserId).update({"reviewed_by_user_id": None}, synchronize_session=False)
    Db.query(BrainSmartPracticeItem).filter(BrainSmartPracticeItem.reviewed_by_user_id == UserId).update({"reviewed_by_user_id": None}, synchronize_session=False)
    Db.query(BrainSmartSetting).filter(BrainSmartSetting.updated_by_user_id == UserId).update({"updated_by_user_id": None}, synchronize_session=False)
