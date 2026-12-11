"""Correcting and withdrawing an activity after students have it (the
client's F7: corrections are made by item ID through an auditable correction
or void).

Correct: an admin fixes an activity's answer (or its explanation). The item
and every student's frozen copy of it take the new answer, and every marked
round of it (scored and practice) is marked again. Scores can go up or down;
the change is recorded with the before and after.

Withdraw: the activity is void for everyone. New students never get it
(the item is VOID) and students who have it see it as withdrawn: it can no
longer be played and is left out of every count. Nothing is deleted.
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import User
from app.models.brain_smart import BrainSmartAssignment, BrainSmartAttempt, BrainSmartAudit, BrainSmartItem
from app.services.brain_smart import content, grading, play

MIN_REASON = 5


def _Reason(Reason: str | None) -> str:
    Text = " ".join(str(Reason or "").split())
    if len(Text) < MIN_REASON:
        api_error(422, "BRAIN_SMART_REASON", "Say why, in a few words.")
    if len(Text) > 300:
        api_error(422, "BRAIN_SMART_REASON", "Keep the reason under 300 characters.")
    return Text


def _Item(Db: Session, ItemId: str) -> BrainSmartItem:
    Item = Db.get(BrainSmartItem, ItemId)
    if Item is None:
        api_error(404, "BRAIN_SMART_NOT_FOUND", "Activity not found.")
    return Item


def CheckAnswer(Field: dict[str, Any], Value: Any) -> Any:
    """An answer an admin gives for one field, checked against what the field
    can take; returns it in the form the marking compares."""
    Type = str(Field.get("type") or "")
    Prompt = Field.get("prompt") or Field.get("id")
    if Type == "integer":
        if isinstance(Value, bool) or not isinstance(Value, (int, float, str)):
            api_error(422, "BRAIN_SMART_ANSWER", f"{Prompt}: give a whole number.")
        try:
            Number = int(str(Value).strip())
        except ValueError:
            api_error(422, "BRAIN_SMART_ANSWER", f"{Prompt}: give a whole number.")
        Low, High = Field.get("min"), Field.get("max")
        if (Low is not None and Number < int(Low)) or (High is not None and Number > int(High)):
            api_error(422, "BRAIN_SMART_ANSWER", f"{Prompt}: the answer must be from {Low} to {High}.")
        return Number
    if Type == "single_choice":
        Options = [str(Option.get("id")) for Option in Field.get("options") or []]
        if str(Value) not in Options:
            api_error(422, "BRAIN_SMART_ANSWER", f"{Prompt}: choose one of {', '.join(Options)}.")
        return str(Value)
    if Type == "ordered_tokens":
        Tokens = {str(Token.get("id")) for Token in Field.get("tokens") or []}
        Length = int(Field.get("length") or 0)
        if not isinstance(Value, list) or len(Value) != Length or any(str(Token) not in Tokens for Token in Value):
            api_error(422, "BRAIN_SMART_ANSWER", f"{Prompt}: put {Length} pieces in order.")
        return [str(Token) for Token in Value]
    if Type == "short_text":
        Answers = Value if isinstance(Value, list) else [Value]
        Clean = [" ".join(str(Answer).split()) for Answer in Answers if str(Answer or "").strip()]
        if not Clean:
            api_error(422, "BRAIN_SMART_ANSWER", f"{Prompt}: give at least one accepted answer.")
        return Clean
    api_error(422, "BRAIN_SMART_ANSWER", f"{Prompt}: this kind of answer can't be corrected here.")


def Impact(Db: Session, ItemId: str) -> dict[str, Any]:
    """Who has this activity, and how many of their rounds are marked."""
    Item = _Item(Db, ItemId)
    Rows = Db.query(BrainSmartAssignment).filter(BrainSmartAssignment.item_id == Item.id).all()
    Ids = [Row.id for Row in Rows]
    Attempts = play._Attempts(Db, Ids)
    Live = [Row for Row in Rows if Row.withdrawn_at is None]
    return {
        "itemId": Item.id,
        "students": len({Row.student_id for Row in Live}),
        "withdrawn": len(Rows) - len(Live),
        "scored": sum(1 for Row in Live if play.FirstMarked(Attempts.get(Row.id, [])) is not None),
        "practice": sum(1 for Row in Live for Try in Attempts.get(Row.id, []) if Try.kind == play.PRACTICE and Try.status == play.MARKED),
    }


def Correct(Db: Session, Actor: User | None, ItemId: str, Answers: dict[str, Any] | None, Feedback: str | None, Reason: str | None) -> dict[str, Any]:
    Reason = _Reason(Reason)
    Item = _Item(Db, ItemId)
    Public = content.PublicData(Item)
    Key = content.KeyData(Item)
    Fields = {str(Field.get("id")): Field for Field in Public.get("fields") or []}
    NewFields = dict(Key.get("fields") or {})
    for Name, Value in (Answers or {}).items():
        if Name not in Fields:
            api_error(422, "BRAIN_SMART_ANSWER", "That answer is not part of this activity.")
        NewFields[Name] = CheckAnswer(Fields[Name], Value)
    NewFeedback = " ".join(str(Feedback).split()) if Feedback is not None and str(Feedback).strip() else Key.get("feedback")
    if NewFields == (Key.get("fields") or {}) and NewFeedback == Key.get("feedback"):
        api_error(409, "BRAIN_SMART_NO_CHANGE", "Nothing was changed.")
    NewKey = {**Key, "fields": NewFields, "feedback": NewFeedback}
    Item.key_json = json.dumps(NewKey, ensure_ascii=False)

    Rows = Db.query(BrainSmartAssignment).filter(BrainSmartAssignment.item_id == Item.id).with_for_update().all()
    Attempts = play._Attempts(Db, [Row.id for Row in Rows])
    Remarked = 0
    Changed = 0
    Up = 0
    Down = 0
    for Assignment in Rows:
        Frozen = json.loads(Assignment.key_json)
        Frozen["fields"] = NewFields
        Frozen["feedback"] = NewFeedback
        Assignment.key_json = json.dumps(Frozen, ensure_ascii=False)
        Types = grading.FieldTypes(json.loads(Assignment.public_json))
        Counted = play.FirstMarked(Attempts.get(Assignment.id, []))
        for Try in Attempts.get(Assignment.id, []):
            if Try.status != play.MARKED:
                continue
            Before = float(Try.points or 0)
            Try.points = float(grading.Score(Frozen, json.loads(Try.responses_json or "{}"), Types))
            Remarked += 1
            if Counted is not None and Try.id == Counted.id and Try.points != Before:
                Changed += 1
                Up += Try.points > Before
                Down += Try.points < Before
    Result = {"assignments": len(Rows), "remarked": Remarked, "scoresChanged": Changed, "scoresUp": Up, "scoresDown": Down}
    Db.add(BrainSmartAudit(
        action="ITEM_CORRECTED",
        item_id=Item.id,
        actor_user_id=Actor.id if Actor else None,
        reason=Reason,
        before_json=json.dumps({"fields": Key.get("fields"), "feedback": Key.get("feedback")}, ensure_ascii=False),
        after_json=json.dumps({"fields": NewFields, "feedback": NewFeedback, **Result}, ensure_ascii=False),
    ))
    Db.commit()
    return Result


def Withdraw(Db: Session, Actor: User | None, ItemId: str, Reason: str | None) -> dict[str, Any]:
    Reason = _Reason(Reason)
    Item = _Item(Db, ItemId)
    At = play.Now()
    WasStatus = Item.review_status
    Item.review_status = content.VOID
    Item.review_note = Reason
    Item.reviewed_by_user_id = Actor.id if Actor else None
    Item.reviewed_at = At
    Rows = (
        Db.query(BrainSmartAssignment)
        .filter(BrainSmartAssignment.item_id == Item.id, BrainSmartAssignment.withdrawn_at.is_(None))
        .with_for_update()
        .all()
    )
    Ids = [Row.id for Row in Rows]
    for Row in Rows:
        Row.withdrawn_at = At
        Row.withdrawn_reason = Reason
    Closed = 0
    if Ids:
        for Try in Db.query(BrainSmartAttempt).filter(BrainSmartAttempt.assignment_id.in_(Ids), BrainSmartAttempt.status == play.IN_PROGRESS).all():
            Try.status = play.VOID
            Try.void_reason = "The activity was withdrawn."
            Try.finished_at = At
            Closed += 1
    Result = {"withdrawn": len(Rows), "students": len({Row.student_id for Row in Rows}), "openRoundsClosed": Closed}
    Db.add(BrainSmartAudit(
        action="ITEM_WITHDRAWN",
        item_id=Item.id,
        actor_user_id=Actor.id if Actor else None,
        reason=Reason,
        before_json=json.dumps({"status": WasStatus}),
        after_json=json.dumps({"status": content.VOID, **Result}),
    ))
    Db.commit()
    return Result


def History(Db: Session, ItemId: str) -> list[dict[str, Any]]:
    """Corrections and withdrawals of one activity, newest first."""
    Rows = (
        Db.query(BrainSmartAudit)
        .filter(BrainSmartAudit.item_id == ItemId, BrainSmartAudit.action.in_(("ITEM_CORRECTED", "ITEM_WITHDRAWN")))
        .order_by(BrainSmartAudit.created_at.desc())
        .all()
    )
    Names = {Row.id: Row.full_name for Row in Db.query(User).filter(User.id.in_({Row.actor_user_id for Row in Rows if Row.actor_user_id})).all()} if Rows else {}
    return [
        {"action": Row.action, "at": play._Iso(Row.created_at), "by": Names.get(Row.actor_user_id or "", "Staff"), "reason": Row.reason, "after": json.loads(Row.after_json or "{}")}
        for Row in Rows
    ]
