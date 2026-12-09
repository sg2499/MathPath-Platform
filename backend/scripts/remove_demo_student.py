"""Remove a demo student completely (2026-12-09, Shailesh: "the shailesh
gupta test student part needs to be removed completely as we no longer need
it and no communication should be sent to that student's parents").

Only a demo student (students.is_demo) can be removed this way. Everything
that points at the student or at their login is found from the database's
own links (foreign keys), so nothing is missed: invoices and their lines,
receipts and payment lines, online orders, follow-ups, WhatsApp messages,
numbers and replies, practice and assessment work, notifications, batches,
and so on, then the student and the login. Audit logs keep their entry with
the reference cleared.

Read-only unless --apply. Back up first.

    PYTHONPATH=. .venv/bin/python scripts/remove_demo_student.py --code MP-ST-001
    PYTHONPATH=. .venv/bin/python scripts/remove_demo_student.py --code MP-ST-001 --apply
"""
from __future__ import annotations

import argparse
from collections import defaultdict

from sqlalchemy import MetaData, select, update

from app.database import SessionLocal

KEEP_TABLES_LIKE = ("audit",)  # entries kept, the reference cleared


def _Keep(Table) -> bool:
    return any(Word in Table.name for Word in KEEP_TABLES_LIKE)


def Plan(Db, Meta: MetaData, StudentId: str, UserId: str | None) -> tuple[dict[str, set], list[tuple]]:
    """(rows to delete per table, references to clear) for the student."""
    Doomed: dict[str, set] = defaultdict(set)
    Doomed["students"].add(StudentId)
    if UserId:
        Doomed["users"].add(UserId)
    Clear: list[tuple] = []
    Queue = [("students", StudentId)] + ([("users", UserId)] if UserId else [])
    Seen = set(Queue)
    while Queue:
        Parent, Value = Queue.pop()
        for Table in Meta.sorted_tables:
            for Key in Table.foreign_keys:
                if Key.column.table.name != Parent or Key.column.name != "id":
                    continue
                Column = Key.parent
                if _Keep(Table) and Column.nullable:
                    Clear.append((Table, Column, Value))
                    continue
                Ids = [Row[0] for Row in Db.execute(select(Table.c.id).where(Column == Value))] if "id" in Table.c else []
                if "id" not in Table.c:
                    Clear.append((Table, Column, Value, "DELETE"))
                for Id in Ids:
                    if (Table.name, Id) in Seen:
                        continue
                    Seen.add((Table.name, Id))
                    Doomed[Table.name].add(Id)
                    Queue.append((Table.name, Id))
    return Doomed, Clear


def Remove(Db, Code: str, *, Apply: bool) -> list[str]:
    """Report (and with Apply, do) the removal. Returns the report lines."""
    Meta = MetaData()
    Meta.reflect(bind=Db.get_bind())
    Students = Meta.tables["students"]
    Row = Db.execute(select(Students.c.id, Students.c.user_id, Students.c.is_demo).where(Students.c.student_code == Code)).first()
    if Row is None:
        return [f"No student {Code}."]
    if not Row.is_demo:
        return [f"{Code} is not a demo student: refusing."]
    Doomed, Clear = Plan(Db, Meta, Row.id, Row.user_id)
    Lines = [f"  delete {len(Doomed[Name]):>5}  {Name}" for Name in sorted(Doomed)]
    Cleared: dict[str, int] = defaultdict(int)
    for Item in Clear:
        Cleared[f"{'delete' if len(Item) == 4 else 'clear '} {Item[0].name}.{Item[1].name}"] += 1
    Lines += [f"  {Name.split(' ', 1)[0]} {Count:>5}  {Name.split(' ', 1)[1]}" for Name, Count in sorted(Cleared.items())]
    if not Apply:
        return Lines + ["Dry run: nothing changed. Add --apply to remove."]
    for Item in Clear:
        Table, Column, Value = Item[0], Item[1], Item[2]
        if len(Item) == 4:
            Db.execute(Table.delete().where(Column == Value))
        else:
            Db.execute(update(Table).where(Column == Value).values({Column.name: None}))
    for Table in reversed(Meta.sorted_tables):
        Ids = Doomed.get(Table.name)
        if Ids:
            Db.execute(Table.delete().where(Table.c.id.in_(list(Ids))))
    Db.commit()
    return Lines + [f"Removed {Code} and everything linked to it."]


def main() -> None:
    Parser = argparse.ArgumentParser()
    Parser.add_argument("--code", required=True)
    Parser.add_argument("--apply", action="store_true")
    Args = Parser.parse_args()
    Db = SessionLocal()
    try:
        for Line in Remove(Db, Args.code, Apply=Args.apply):
            print(Line)
    except Exception:
        Db.rollback()
        raise
    finally:
        Db.close()


if __name__ == "__main__":
    main()
