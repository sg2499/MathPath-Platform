"""Stock taken out for something other than a student (2026-12-29, Shailesh:
"we have teachers coming in for abacus training for which we need to take
out books from our inventory, or any other internal reasons ... the invoice
cannot be generated against a student, that has to be different").

  * An entry (MP-IU-0001) says who it was given to, why, from which centre
    and when. Its items are its stock movements, taken all together or not
    at all, and never below zero.
  * TakeBack: some or all of it came back in good condition.
  * CancelInternalUse: the entry was a mistake; whatever is still out goes
    back. Nothing is ever edited or deleted.
  * Like a write-off, it is recorded whether or not tracking is on.
  * Free, or billed to the person it was given to (internal_bills.py).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.models import FeeItem, InternalBill, InternalUse, PaymentCentre, StockMovement, User
from app.services.payments import internal_bills
from app.services.payments.audit import WritePaymentAudit
from app.services.payments.inventory_service import (
    LockBalances,
    ShortMessage,
    _Clean,
    _Lines,
    _Move,
    _ParseDay,
    _Quantity,
    _StockCentre,
    _StockItem,
    _Today,
)
from app.services.payments.numbering import TakeNextNumber

PURPOSES = {
    "TEACHER_TRAINING": "Teacher Training",
    "OFFICE_USE": "Office Use",
    "SAMPLE": "Demo Or Sample",
    "EVENT_GIFT": "Event Or Gift",
    "OTHER": "Other",
}


def _Out(db: Session, EntryIds: list[str]) -> dict[str, dict[str, dict[str, int]]]:
    """entry -> item -> taken and returned, from the movements."""
    Result: dict[str, dict[str, dict[str, int]]] = {Id: {} for Id in EntryIds}
    if not EntryIds:
        return Result
    for EntryId, ItemId, Type, Total in (
        db.query(StockMovement.internal_use_id, StockMovement.fee_item_id, StockMovement.movement_type, func.sum(StockMovement.quantity))
        .filter(StockMovement.internal_use_id.in_(EntryIds))
        .group_by(StockMovement.internal_use_id, StockMovement.fee_item_id, StockMovement.movement_type)
        .all()
    ):
        Row = Result[EntryId].setdefault(ItemId, {"taken": 0, "returned": 0})
        if Type == "INTERNAL_USE":
            Row["taken"] = -int(Total or 0)
        elif Type == "INTERNAL_RETURN":
            Row["returned"] = int(Total or 0)
    return Result


def _Payloads(db: Session, Rows: list[InternalUse]) -> list[dict[str, Any]]:
    Out = _Out(db, [Row.id for Row in Rows])
    ItemIds = {ItemId for Items in Out.values() for ItemId in Items}
    Items = {Row.id: Row for Row in db.query(FeeItem).filter(FeeItem.id.in_(ItemIds)).all()} if ItemIds else {}
    Centres = {Row.id: Row.name for Row in db.query(PaymentCentre).all()}
    Bills = {Row.internal_use_id: Row for Row in db.query(InternalBill).filter(InternalBill.internal_use_id.in_([Row.id for Row in Rows])).all()} if Rows else {}
    Result = []
    for Row in Rows:
        Lines = [
            {
                "feeItemId": ItemId,
                "name": Items[ItemId].name if ItemId in Items else "",
                "taken": Count["taken"],
                "returned": Count["returned"],
                "stillOut": Count["taken"] - Count["returned"],
            }
            for ItemId, Count in Out[Row.id].items()
        ]
        Lines.sort(key=lambda Line: (Items[Line["feeItemId"]].display_order if Line["feeItemId"] in Items else 0, Line["name"]))
        Result.append({
            "entryId": Row.id,
            "entryNumber": Row.entry_number,
            "date": Row.use_date.isoformat(),
            "givenTo": Row.given_to,
            "purpose": Row.purpose,
            "purposeLabel": PURPOSES.get(Row.purpose, Row.purpose),
            "note": Row.note,
            "centreId": Row.centre_id,
            "centreName": Centres.get(Row.centre_id, ""),
            "status": Row.status,
            "bill": internal_bills.BillPayload(Bills[Row.id]) if Row.id in Bills else None,
            "items": Lines,
            "taken": sum(Line["taken"] for Line in Lines),
            "returned": sum(Line["returned"] for Line in Lines),
            "stillOut": sum(Line["stillOut"] for Line in Lines),
            "createdByName": Row.created_by_name,
            "createdAt": Row.created_at.isoformat() if Row.created_at else None,
            "cancelReason": Row.cancel_reason,
            "cancelledByName": Row.cancelled_by_name,
            "cancelledAt": Row.cancelled_at.isoformat() if Row.cancelled_at else None,
        })
    return Result


def _Audit(db: Session, Entry: InternalUse, Action: str, Actor: User | None, Items: list[tuple[str, int]], Day: str, Reason: str | None = None) -> None:
    Centre = db.get(PaymentCentre, Entry.centre_id)
    WritePaymentAudit(db, EntityType="STOCK", EntityId=Entry.id, Action=Action, Actor=Actor, After={
        "entry": Entry.entry_number, "givenTo": Entry.given_to, "purpose": PURPOSES.get(Entry.purpose, Entry.purpose),
        "centre": Centre.name if Centre else None, "date": Day, "items": [{"item": Name, "quantity": Quantity} for Name, Quantity in Items],
    }, Reason=Reason)


def _Needs(db: Session, Request: dict[str, Any]) -> list[tuple[FeeItem, int]]:
    """Each item once, however many rows it was typed on."""
    Totals: dict[str, int] = {}
    Items: dict[str, FeeItem] = {}
    for Line in _Lines(Request):
        Item = _StockItem(db, Line.get("feeItemId"))
        Items[Item.id] = Item
        Totals[Item.id] = Totals.get(Item.id, 0) + _Quantity(Line.get("quantity"))
    return [(Items[Id], Quantity) for Id, Quantity in Totals.items()]


def _Previous(db: Session, Key: str) -> dict[str, Any] | None:
    Row = db.query(InternalUse).filter(InternalUse.idempotency_key == Key).first()
    return _Payloads(db, [Row])[0] if Row else None


def RecordInternalUse(db: Session, *, Request: dict[str, Any], IdempotencyKey: str, Actor: User | None) -> dict[str, Any]:
    Key = (IdempotencyKey or "").strip()
    if len(Key) < 8:
        api_error(422, "IDEMPOTENCY_KEY_INVALID", "Refresh the page and try again.")
    Done = _Previous(db, Key)
    if Done:
        return Done
    GivenTo = _Clean(Request.get("givenTo"), 150)
    if not GivenTo:
        api_error(422, "GIVEN_TO_REQUIRED", "Please say who it is given to.")
    Purpose = str(Request.get("purpose") or "").strip().upper()
    if Purpose not in PURPOSES:
        api_error(422, "PURPOSE_REQUIRED", "Choose what it is for.")
    Note = _Clean(Request.get("note"), 300)
    if Purpose == "OTHER" and not Note:
        api_error(422, "NOTE_REQUIRED", "Please add a note saying what it is for.")
    Centre = _StockCentre(db, Request.get("centreId"))
    Day = _ParseDay(Request.get("date"))
    Needs = _Needs(db, Request)
    Billing = internal_bills.CheckedBill(db, Request, Needs, Day) if Request.get("billed") else None
    try:
        Balances = LockBalances(db, [(Item.id, Centre.id) for Item, _ in Needs])
        # The same press twice, on the last piece: the first one took it.
        Done = _Previous(db, Key)
        if Done:
            db.rollback()
            return Done
        Short = [
            {"name": Item.name, "centreName": Centre.name, "inStock": Balances[(Item.id, Centre.id)].quantity, "needed": Quantity}
            for Item, Quantity in Needs if Balances[(Item.id, Centre.id)].quantity < Quantity
        ]
        if Short:
            api_error(409, "OUT_OF_STOCK", ShortMessage(Short))
        Entry = InternalUse(
            entry_number=TakeNextNumber(db, "INTERNAL_USE"), given_to=GivenTo, purpose=Purpose, note=Note, centre_id=Centre.id, use_date=Day,
            idempotency_key=Key, created_by_user_id=Actor.id if Actor else None, created_by_name=Actor.full_name if Actor else None,
        )
        db.add(Entry)
        db.flush()
        for Item, Quantity in Needs:
            _Move(db, Balances[(Item.id, Centre.id)], Type="INTERNAL_USE", Quantity=-Quantity, Day=Day, Actor=Actor, internal_use_id=Entry.id,
                  reason=PURPOSES[Purpose] + (f": {Note}" if Note else ""))
        _Audit(db, Entry, "INTERNAL_USE", Actor, [(Item.name, Quantity) for Item, Quantity in Needs], Day.isoformat(), Note)
        if Billing:
            internal_bills.RaiseBill(db, Entry, Billing, PURPOSES[Purpose], Actor)
        db.commit()
    except IntegrityError:
        # The same press, twice at once: the first one stands.
        db.rollback()
        Done = _Previous(db, Key)
        if Done:
            return Done
        raise
    return _Payloads(db, [Entry])[0]


def _LockEntry(db: Session, EntryId: str) -> InternalUse:
    Entry = db.query(InternalUse).filter(InternalUse.id == str(EntryId or "")).with_for_update().first()
    if not Entry:
        api_error(404, "INTERNAL_USE_NOT_FOUND", "This entry was not found. Refresh and try again.")
    db.refresh(Entry)
    if Entry.status == "CANCELLED":
        api_error(409, "INTERNAL_USE_CANCELLED", f"{Entry.entry_number} is already cancelled.")
    return Entry


def _PutBack(db: Session, Entry: InternalUse, Wanted: dict[str, int], Day, Reason: str | None, Actor: User | None) -> list[tuple[str, int]]:
    """No check that the centre still keeps stock or the item is still
    counted: what went out can always come back, as with a cancelled invoice."""
    Balances = LockBalances(db, [(ItemId, Entry.centre_id) for ItemId in Wanted])
    Names = {Row.id: Row.name for Row in db.query(FeeItem).filter(FeeItem.id.in_(list(Wanted))).all()}
    for ItemId, Quantity in Wanted.items():
        _Move(db, Balances[(ItemId, Entry.centre_id)], Type="INTERNAL_RETURN", Quantity=Quantity, Day=Day, Actor=Actor, internal_use_id=Entry.id, reason=Reason)
    return [(Names.get(ItemId, ""), Quantity) for ItemId, Quantity in Wanted.items()]


def TakeBack(db: Session, *, EntryId: str, Request: dict[str, Any], Actor: User | None) -> dict[str, Any]:
    Entry = _LockEntry(db, EntryId)
    Bill = internal_bills.BillOf(db, Entry.id)
    if Bill:
        # A bill always says what was sold, so it is cancelled whole.
        api_error(409, "BILLED", f"This was billed on {Bill.bill_number}. Cancel it, then make a new entry for what was kept.")
    Day = _ParseDay(Request.get("date"))
    if Day < Entry.use_date:
        api_error(422, "DATE_BEFORE_USE", f"It was given on {Entry.use_date.strftime('%d %b %Y')}, so it cannot come back before that.")
    Note = _Clean(Request.get("note"), 300)
    Still = {ItemId: Row["taken"] - Row["returned"] for ItemId, Row in _Out(db, [Entry.id])[Entry.id].items()}
    Wanted: dict[str, int] = {}
    for Line in _Lines(Request):
        ItemId = str(Line["feeItemId"])
        Wanted[ItemId] = Wanted.get(ItemId, 0) + _Quantity(Line.get("quantity"))
    for ItemId, Quantity in Wanted.items():
        if Quantity > Still.get(ItemId, 0):
            Item = db.get(FeeItem, ItemId)
            api_error(422, "MORE_THAN_OUT", f"Only {Still.get(ItemId, 0)} of {Item.name if Item else 'this item'} {'is' if Still.get(ItemId, 0) == 1 else 'are'} still out on {Entry.entry_number}.")
    Items = _PutBack(db, Entry, Wanted, Day, Note, Actor)
    _Audit(db, Entry, "INTERNAL_RETURN", Actor, Items, Day.isoformat(), Note)
    db.commit()
    return _Payloads(db, [Entry])[0]


def CancelInternalUse(db: Session, *, EntryId: str, Reason: Any, Actor: User | None, Refund: dict[str, Any] | None = None) -> dict[str, Any]:
    Entry = _LockEntry(db, EntryId)
    Why = _Clean(Reason, 300)
    if not Why:
        api_error(422, "REASON_REQUIRED", "Please say why this entry is being cancelled.")
    Bill = internal_bills.BillOf(db, Entry.id)
    if Bill:
        internal_bills.CancelBill(db, Bill, Why, Refund or {}, Actor)
    Still = {ItemId: Row["taken"] - Row["returned"] for ItemId, Row in _Out(db, [Entry.id])[Entry.id].items() if Row["taken"] > Row["returned"]}
    Items = _PutBack(db, Entry, Still, _Today(), f"{Entry.entry_number} cancelled: {Why}", Actor) if Still else []
    Entry.status = "CANCELLED"
    Entry.cancel_reason = Why
    Entry.cancelled_at = datetime.now(timezone.utc)
    Entry.cancelled_by_name = Actor.full_name if Actor else None
    _Audit(db, Entry, "INTERNAL_CANCEL", Actor, Items, _Today().isoformat(), Why)
    db.commit()
    return _Payloads(db, [Entry])[0]


def RecordBillPayment(db: Session, *, EntryId: str, Request: dict[str, Any], Actor: User | None) -> dict[str, Any]:
    Entry = _LockEntry(db, EntryId)
    Bill = internal_bills.BillOf(db, Entry.id)
    if not Bill:
        api_error(409, "NOT_BILLED", f"{Entry.entry_number} was given free, so there is nothing to collect.")
    internal_bills.PayBill(db, Bill, Request, Actor)
    db.commit()
    return _Payloads(db, [Entry])[0]


def PreviewBill(db: Session, *, Request: dict[str, Any]) -> dict[str, Any]:
    """The bill's lines and totals, before anything is saved."""
    return internal_bills.PreviewPayload(internal_bills.CheckedBill(db, {**Request, "payment": None}, _Needs(db, Request), _ParseDay(Request.get("date")), Preview=True))


def _Filtered(db: Session, Filters: dict[str, Any]):
    from app.services.payments.invoices_service import _ParseDate

    Query = db.query(InternalUse)
    if str(Filters.get("purpose") or "").upper() in PURPOSES:
        Query = Query.filter(InternalUse.purpose == str(Filters["purpose"]).upper())
    if Filters.get("centreId"):
        Query = Query.filter(InternalUse.centre_id == Filters["centreId"])
    Status = str(Filters.get("status") or "").upper()
    if Status in ("RECORDED", "CANCELLED"):
        Query = Query.filter(InternalUse.status == Status)
    elif Status in ("FREE", "BILLED", "TO_COLLECT"):
        Billed = db.query(InternalBill.internal_use_id)
        if Status == "TO_COLLECT":
            Billed = Billed.filter(InternalBill.status == "PENDING")
        Query = Query.filter(InternalUse.status == "RECORDED", InternalUse.id.notin_(Billed) if Status == "FREE" else InternalUse.id.in_(Billed))
    From = _ParseDate(Filters.get("dateFrom"), "From date")
    To = _ParseDate(Filters.get("dateTo"), "To date")
    if From:
        Query = Query.filter(InternalUse.use_date >= From)
    if To:
        Query = Query.filter(InternalUse.use_date <= To)
    Search = _Clean(Filters.get("search"), 80)
    if Search:
        Like = "%" + Search.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        ByItem = (
            db.query(StockMovement.internal_use_id)
            .join(FeeItem, FeeItem.id == StockMovement.fee_item_id)
            .filter(StockMovement.internal_use_id.isnot(None), func.lower(FeeItem.name).like(Like, escape="\\"))
        )
        Query = Query.filter(or_(
            func.lower(InternalUse.given_to).like(Like, escape="\\"),
            func.lower(InternalUse.entry_number).like(Like, escape="\\"),
            func.lower(func.coalesce(InternalUse.note, "")).like(Like, escape="\\"),
            InternalUse.id.in_(ByItem),
            InternalUse.id.in_(db.query(InternalBill.internal_use_id).filter(func.lower(InternalBill.bill_number).like(Like, escape="\\"))),
        ))
    return Query


def ListInternalUses(db: Session, *, Filters: dict[str, Any], Page: int = 1, PageSize: int = 25) -> dict[str, Any]:
    Page = max(1, int(Page or 1))
    PageSize = max(1, min(int(PageSize or 25), 100))
    Query = _Filtered(db, Filters)
    Total = Query.count()
    Rows = Query.order_by(InternalUse.use_date.desc(), InternalUse.created_at.desc(), InternalUse.id.desc()).offset((Page - 1) * PageSize).limit(PageSize).all()
    # Over everything the filters match, not only this page; cancelled
    # entries took nothing in the end.
    Live = Query.filter(InternalUse.status == "RECORDED").with_entities(InternalUse.id)
    Sums = dict(
        db.query(StockMovement.movement_type, func.sum(StockMovement.quantity))
        .filter(StockMovement.internal_use_id.in_(Live))
        .group_by(StockMovement.movement_type)
        .all()
    )
    Taken, Returned = -int(Sums.get("INTERNAL_USE") or 0), int(Sums.get("INTERNAL_RETURN") or 0)
    return {
        "page": Page, "pageSize": PageSize, "totalCount": Total,
        "taken": Taken, "returned": Returned, "stillOut": Taken - Returned,
        "toCollect": internal_bills.ToCollect(db, Live),
        "purposes": [{"key": Key, "label": Label} for Key, Label in PURPOSES.items()],
        "entries": _Payloads(db, Rows),
    }
