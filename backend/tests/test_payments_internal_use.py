"""Stock taken out without a student invoice (2026-12-29, Shailesh: teacher
training "or any other internal reasons")."""

import io
from datetime import date

import pytest
from openpyxl import load_workbook
from sqlalchemy import create_engine, inspect, text

from app.dependencies import get_current_user
from app.models import FeeItem, InternalUse, PaymentAuditLog, PaymentCentre, PaymentInvoice, StockMovement, User
from app.services import schema_migration
from app.services.payments import insights_service as insights
from app.services.payments import internal_use_service as internal
from app.services.payments import inventory_service as stock
from app.services.payments import invoices_service as inv
from app.services.payments import ledger_reports as reports
from app.services.payments import numbering
from tests.test_payments_billing_release2 import KEY, _balance, _opening, _track, _world
from tests.test_payments_phase2_invoices import _code

TODAY = date(2026, 12, 29)


@pytest.fixture(autouse=True)
def _today(monkeypatch):
    monkeypatch.setattr(inv, "TodayInIndia", lambda: TODAY)


@pytest.fixture()
def world():
    db, admin, second, items, centres = _world()
    _track(db, admin)
    _opening(db, admin, centres["RAJARHAT"], {items["Preparatory Level 1 Content Charges"]: 4, items["Abacus Tool"]: 10})
    return db, admin, items, centres


def _give(world, wanted, **extra):
    db, admin, items, centres = world
    request = {"givenTo": "Rina Das", "purpose": "TEACHER_TRAINING", "centreId": centres["RAJARHAT"], "date": "2026-12-28",
               "lines": [{"feeItemId": items[name], "quantity": quantity} for name, quantity in wanted], **extra}
    return internal.RecordInternalUse(db, Request=request, IdempotencyKey=extra.pop("key", None) or next(KEY), Actor=admin)


BOOK, ABACUS = "Preparatory Level 1 Content Charges", "Abacus Tool"


def test_an_entry_takes_the_stock_and_touches_no_invoice(world):
    db, admin, items, centres = world
    before = db.query(PaymentInvoice).count()
    entry = _give(world, [(BOOK, 1), (ABACUS, 1), (ABACUS, 1)], note="  January   batch ")
    assert (entry["entryNumber"], entry["givenTo"], entry["purposeLabel"], entry["note"]) == ("MP-IU-0001", "Rina Das", "Teacher Training", "January batch")
    assert (entry["taken"], entry["returned"], entry["stillOut"], entry["createdByName"]) == (3, 0, 3, "Admin One")
    assert _balance(db, items[BOOK], centres["RAJARHAT"]) == 3 and _balance(db, items[ABACUS], centres["RAJARHAT"]) == 8
    assert db.query(PaymentInvoice).count() == before
    summary = stock.StockSummary(db)
    row = next(row for row in summary["items"] if row["feeItemId"] == items[ABACUS])["centres"][0]
    assert summary["ledgerMatches"] and (row["internalUse"], row["internalReturned"], row["writtenOff"], row["issued"]) == (2, 0, 0, 0)
    assert _give(world, [(BOOK, 1)])["entryNumber"] == "MP-IU-0002"


def test_short_stock_takes_nothing_at_all(world):
    db, admin, items, centres = world
    with pytest.raises(Exception) as caught:
        _give(world, [(ABACUS, 2), (BOOK, 5)])
    assert _code(caught) == "OUT_OF_STOCK" and "4 in stock at Rajarhat, 5 needed" in caught.value.detail["message"]
    db.rollback()
    assert _balance(db, items[ABACUS], centres["RAJARHAT"]) == 10 and db.query(InternalUse).count() == 0
    assert _give(world, [(BOOK, 4)])["entryNumber"] == "MP-IU-0001"  # no number was burnt


@pytest.mark.parametrize("change, code", [
    ({"givenTo": "  "}, "GIVEN_TO_REQUIRED"),
    ({"purpose": "PARTY"}, "PURPOSE_REQUIRED"),
    ({"purpose": "OTHER"}, "NOTE_REQUIRED"),
    ({"date": "2026-12-30"}, "DATE_IN_FUTURE"),
    ({"centreId": None}, "CENTRE_REQUIRED"),
    ({"lines": []}, "LINES_REQUIRED"),
])
def test_what_an_entry_needs(world, change, code):
    with pytest.raises(Exception) as caught:
        _give(world, [(BOOK, 1)], **change)
    assert _code(caught) == code


def test_the_same_press_twice_is_one_entry(world):
    db, admin, items, centres = world
    first = _give(world, [(BOOK, 1)], key="same-key-0001")
    assert _give(world, [(BOOK, 1)], key="same-key-0001")["entryId"] == first["entryId"]
    assert _balance(db, items[BOOK], centres["RAJARHAT"]) == 3


def test_some_comes_back_then_never_more_than_went_out(world):
    db, admin, items, centres = world
    entry = _give(world, [(BOOK, 2), (ABACUS, 3)])

    def back(item, quantity, day="2026-12-29"):
        return internal.TakeBack(db, EntryId=entry["entryId"], Request={"date": day, "lines": [{"feeItemId": items[item], "quantity": quantity}]}, Actor=admin)

    after = back(ABACUS, 2)
    assert (after["returned"], after["stillOut"], after["status"]) == (2, 3, "RECORDED")
    assert _balance(db, items[ABACUS], centres["RAJARHAT"]) == 9
    for args, code in (((ABACUS, 2), "MORE_THAN_OUT"), (("Timer", 1), "MORE_THAN_OUT"), ((ABACUS, 1, "2026-12-27"), "DATE_BEFORE_USE")):
        with pytest.raises(Exception) as caught:
            back(*args)
        assert _code(caught) == code
        db.rollback()
    assert stock.StockSummary(db)["ledgerMatches"]


def test_cancel_puts_back_only_what_is_still_out_even_if_the_centre_stopped_keeping_stock(world):
    db, admin, items, centres = world
    entry = _give(world, [(BOOK, 1), (ABACUS, 3)])
    internal.TakeBack(db, EntryId=entry["entryId"], Request={"lines": [{"feeItemId": items[ABACUS], "quantity": 1}]}, Actor=admin)
    with pytest.raises(Exception) as caught:
        internal.CancelInternalUse(db, EntryId=entry["entryId"], Reason=" ", Actor=admin)
    assert _code(caught) == "REASON_REQUIRED"
    db.rollback()
    db.get(PaymentCentre, centres["RAJARHAT"]).holds_stock = False
    db.get(FeeItem, items[BOOK]).is_stock = False
    db.commit()
    done = internal.CancelInternalUse(db, EntryId=entry["entryId"], Reason="wrong person", Actor=admin)
    assert (done["status"], done["stillOut"], done["cancelReason"], done["cancelledByName"]) == ("CANCELLED", 0, "wrong person", "Admin One")
    assert _balance(db, items[BOOK], centres["RAJARHAT"]) == 4 and _balance(db, items[ABACUS], centres["RAJARHAT"]) == 10
    for again in (lambda: internal.CancelInternalUse(db, EntryId=entry["entryId"], Reason="x", Actor=admin),
                  lambda: internal.TakeBack(db, EntryId=entry["entryId"], Request={"lines": [{"feeItemId": items[BOOK], "quantity": 1}]}, Actor=admin)):
        with pytest.raises(Exception) as caught:
            again()
        assert _code(caught) == "INTERNAL_USE_CANCELLED"
        db.rollback()


def test_the_list_filters_searches_and_adds_up(world):
    db, admin, items, centres = world
    _opening(db, admin, centres["LAKETOWN"], {items["Timer"]: 5})
    first = _give(world, [(BOOK, 1), (ABACUS, 2)])
    _give(world, [("Timer", 1)], givenTo="Front desk", purpose="OFFICE_USE", centreId=centres["LAKETOWN"], date="2026-12-20")
    gone = _give(world, [(ABACUS, 5)], givenTo="Mistake")
    internal.CancelInternalUse(db, EntryId=gone["entryId"], Reason="wrong", Actor=admin)
    internal.TakeBack(db, EntryId=first["entryId"], Request={"lines": [{"feeItemId": items[ABACUS], "quantity": 1}]}, Actor=admin)

    def names(**filters):
        return [row["givenTo"] for row in internal.ListInternalUses(db, Filters=filters)["entries"]]

    everything = internal.ListInternalUses(db, Filters={})
    assert (everything["totalCount"], everything["taken"], everything["returned"], everything["stillOut"]) == (3, 4, 1, 3)
    assert names() == ["Mistake", "Rina Das", "Front desk"]
    assert names(search="rina") == names(search="mp-iu-0001") == names(search="preparatory") == ["Rina Das"]
    assert names(search="100%") == [] and names(purpose="OFFICE_USE") == names(centreId=centres["LAKETOWN"]) == names(dateTo="2026-12-21") == ["Front desk"]
    assert names(status="CANCELLED") == ["Mistake"]
    page = internal.ListInternalUses(db, Filters={}, Page=2, PageSize=2)
    assert [row["givenTo"] for row in page["entries"]] == ["Front desk"] and page["taken"] == 4


def test_movements_excel_and_history_name_it(world):
    db, admin, items, centres = world
    entry = _give(world, [(BOOK, 1)])
    internal.TakeBack(db, EntryId=entry["entryId"], Request={"lines": [{"feeItemId": items[BOOK], "quantity": 1}]}, Actor=admin)
    rows = stock.ListMovements(db, Filters={"type": "INTERNAL_USE"})["movements"]
    assert [(row["typeLabel"], row["quantity"], row["internalUseNumber"], row["givenTo"], row["reason"]) for row in rows] == [("Internal use", -1, "MP-IU-0001", "Rina Das", "Teacher Training")]
    book = load_workbook(io.BytesIO(reports.BuildStockWorkbook(stock.StockSummary(db), stock.MovementsForExport(db, Filters={}))))
    head = [cell.value for cell in book["Stock summary"][1]]
    for row in book["Stock summary"].iter_rows(min_row=2, values_only=True):
        line = dict(zip(head, row))
        assert line["Opening"] + line["Received"] + line["Transfer in"] - line["Issued"] + line["Returned"] - line["Transfer out"] - line["Written off"] - line["Internal use"] + line["Back from internal use"] == line["In stock"]
    moves = list(book["Movements"].iter_rows(values_only=True))
    assert len(moves[0]) == len(moves[-1]) and "Rina Das" in moves[-1] and "MP-IU-0001" in moves[-1]
    texts = [row["text"] for row in insights.Activity(db, Type="STOCK")["items"]]
    assert "Took back 1 item from Rina Das at Rajarhat (Preparatory Level 1 Content Charges), MP-IU-0001" in texts
    assert "Gave 1 item from Rajarhat to Rina Das for Teacher Training (Preparatory Level 1 Content Charges), MP-IU-0001" in texts


def test_it_is_recorded_with_tracking_off_like_a_write_off(world):
    db, admin, items, centres = world
    _track(db, admin, on=False)
    _give(world, [(BOOK, 1)])
    assert _balance(db, items[BOOK], centres["RAJARHAT"]) == 3


def test_the_series_is_not_offered_in_document_numbering(world):
    db, *_ = world
    assert [row["key"] for row in numbering.ListNumberSequences(db)] == ["INVOICE", "RECEIPT", "EXPENSE"]


def test_startup_adds_the_column_to_a_database_from_before(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE stock_movements (id VARCHAR PRIMARY KEY, quantity INTEGER)"))
        connection.execute(text("INSERT INTO stock_movements VALUES ('m1', -1)"))
    monkeypatch.setattr(schema_migration, "engine", engine)
    schema_migration.ensure_internal_use_column()
    schema_migration.ensure_internal_use_column()
    assert "internal_use_id" in {column["name"] for column in inspect(engine).get_columns("stock_movements")}
    with engine.connect() as connection:
        assert connection.execute(text("SELECT quantity, internal_use_id FROM stock_movements")).one() == (-1, None)


def test_api_end_to_end_and_admin_only(world):
    from tests.test_payments_phase2_invoices import _api

    db, admin, items, centres = world
    client, app = _api(db, admin)
    base = "/api/admin/payments/inventory/internal-use"
    body = {"givenTo": "Rina Das", "purpose": "TEACHER_TRAINING", "centreId": centres["RAJARHAT"], "lines": [{"feeItemId": items[ABACUS], "quantity": "2"}], "idempotencyKey": "api-iu-0001"}
    try:
        made = client.post(base, json=body)
        assert made.status_code == 200 and made.json()["date"] == "2026-12-29"
        url = f"{base}/{made.json()['entryId']}"
        assert client.post(f"{url}/take-back", json={"lines": [{"feeItemId": items[ABACUS], "quantity": 1}]}).json()["stillOut"] == 1
        assert client.get(base, params={"search": "rina"}).json()["stillOut"] == 1
        assert client.post(f"{url}/cancel", json={"reason": "test"}).json()["status"] == "CANCELLED"
        assert client.post(f"{base}/nope/cancel", json={"reason": "test"}).status_code == 404
        student = db.get(User, "user-yl")
        app.dependency_overrides[get_current_user] = lambda: student
        assert client.get(base).status_code == client.post(base, json=body).status_code == client.post(f"{url}/cancel", json={"reason": "x"}).status_code == 403
    finally:
        app.dependency_overrides.clear()
    assert db.query(StockMovement).filter(StockMovement.internal_use_id.isnot(None)).count() == 3
    assert db.query(PaymentAuditLog).filter(PaymentAuditLog.action.like("INTERNAL_%")).count() == 3
