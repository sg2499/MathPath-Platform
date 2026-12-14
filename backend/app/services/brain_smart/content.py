"""Brain Smart content: importing a pack version and finding an activity.

Each content version is a folder written by backend/brain_smart/
export_content.cjs from the client's pack:

    app/assets/brain_smart/<version>/version.json
    app/assets/brain_smart/<version>/public/<BAND>.json
    app/assets/brain_smart/<version>/keys/<BAND>.json   (server only)

At startup every version folder not yet in the database is imported once,
with every item PENDING review. Only APPROVED items reach students; when two
versions both have an approved item for a slot, the newest version wins for
new assignments (assignments already made keep their frozen copy).
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.models.brain_smart import BrainSmartContentVersion, BrainSmartItem, BrainSmartPracticeItem
from app.services.brain_smart import timing
from app.services.brain_smart.levels import BANDS

LOG = logging.getLogger(__name__)
ASSETS = Path(__file__).resolve().parents[2] / "assets" / "brain_smart"

APPROVED = "APPROVED"
PENDING = "PENDING"
VOID = "VOID"


def VersionFolders() -> list[Path]:
    if not ASSETS.is_dir():
        return []
    return sorted(Folder for Folder in ASSETS.iterdir() if (Folder / "version.json").is_file())


def VersionOrder(Version: str) -> tuple:
    """v1 < v2 < v10."""
    Digits = "".join(Char for Char in Version if Char.isdigit())
    return (int(Digits) if Digits else 0, Version)


def _Checksum(Folder: Path) -> str:
    Hash = hashlib.sha256()
    for Path_ in sorted(Folder.rglob("*.json")):
        Hash.update(Path_.relative_to(Folder).as_posix().encode())
        Hash.update(Path_.read_bytes())
    return Hash.hexdigest()


def ImportVersion(Db: Session, Folder: Path) -> int:
    """Import one version folder. Returns the number of items added (0 when
    it is already there)."""
    Meta = json.loads((Folder / "version.json").read_text())
    Version = str(Meta["version"])
    if Db.query(BrainSmartContentVersion.id).filter(BrainSmartContentVersion.version == Version).first():
        return 0
    Added = 0
    for Band in Meta["bands"]:
        Public = json.loads((Folder / "public" / f"{Band}.json").read_text())
        Keys = json.loads((Folder / "keys" / f"{Band}.json").read_text())
        KeyByLesson = {Lesson["lesson_number"]: Lesson["keys"] for Lesson in Keys["lessons"]}
        Rows = []
        for Lesson in Public["lessons"]:
            LessonKeys = KeyByLesson[Lesson["lesson_number"]]
            for Item in Lesson["challenges"]:
                # Every activity runs two minutes (timing.py): the extra time
                # goes to the answer phase.
                Data = timing.Lengthen(Item["data"]) or Item["data"]
                Window = Data.get("response_window") or Item["response_window"]
                Rows.append(BrainSmartItem(
                    version=Version,
                    band=Band,
                    lesson_number=int(Lesson["lesson_number"]),
                    sheet=int(Item["sheet"]),
                    challenge_id=Item["id"],
                    format=Item.get("format"),
                    title=Item["title"],
                    skill=Item.get("skill"),
                    duration_ms=int(Data.get("duration_ms") or Item["duration_ms"]),
                    window_start_ms=int(Window["start_ms"]),
                    window_end_ms=int(Window["end_ms"]),
                    max_points=int(Item.get("max_points") or 1),
                    public_json=json.dumps(Data, separators=(",", ":"), ensure_ascii=False),
                    key_json=json.dumps(LessonKeys[Item["id"]], separators=(",", ":"), ensure_ascii=False),
                    review_status=PENDING,
                ))
        Db.add_all(Rows)
        Added += len(Rows)
    Added += _ImportPractice(Db, Folder, Version, Meta)
    Db.add(BrainSmartContentVersion(
        version=Version,
        schema_version=int(Meta.get("schema_version") or 0),
        pack_checksum=str(Meta.get("pack_checksum") or _Checksum(Folder)),
        files_json=json.dumps(Meta.get("files") or {}),
        item_count=Added,
    ))
    Db.commit()
    return Added


def _ImportPractice(Db: Session, Folder: Path, Version: str, Meta: dict[str, Any]) -> int:
    """The optional practice library, if this version has one:
    practice/<BAND>.json (what students may see) and practice_keys/<BAND>.json
    (accepted answers, hint, explanation). All PENDING, like activities."""
    Added = 0
    for Band in Meta.get("practice_bands") or []:
        if Band not in BANDS:
            raise ValueError(f"practice for unknown content level {Band}")
        Public = json.loads((Folder / "practice" / f"{Band}.json").read_text())
        Keys = json.loads((Folder / "practice_keys" / f"{Band}.json").read_text())["items"]
        Rows = []
        for Set in Public["sets"]:
            for Position, Item in enumerate(Set["items"]):
                Rows.append(BrainSmartPracticeItem(
                    version=Version,
                    band=Band,
                    set_code=str(Set["code"]),
                    set_title=str(Set.get("title") or Set["code"]),
                    item_code=str(Item["id"]),
                    position=int(Item.get("position", Position)),
                    label=Item.get("label"),
                    topic=Item.get("topic"),
                    skill=Item.get("skill"),
                    public_json=json.dumps(Item["data"], separators=(",", ":"), ensure_ascii=False),
                    key_json=json.dumps(Keys[Item["id"]], separators=(",", ":"), ensure_ascii=False),
                    review_status=PENDING,
                ))
        Db.add_all(Rows)
        Added += len(Rows)
    return Added


def ensure_brain_smart_content(Db: Session) -> None:
    """Startup: import any content version that is not in the database yet.
    Never stops the app from starting."""
    for Folder in VersionFolders():
        try:
            Added = ImportVersion(Db, Folder)
            if Added:
                LOG.info("Brain Smart: imported content %s (%s activities, all pending review)", Folder.name, Added)
        except Exception:  # pragma: no cover - logged, never fatal
            Db.rollback()
            LOG.exception("Brain Smart: could not import content %s", Folder.name)


def ApprovedItem(Db: Session, Band: str, LessonNumber: int, Sheet: int) -> BrainSmartItem | None:
    """The newest APPROVED item for this slot, or None."""
    Rows = (
        Db.query(BrainSmartItem)
        .filter(
            BrainSmartItem.band == Band,
            BrainSmartItem.lesson_number == LessonNumber,
            BrainSmartItem.sheet == Sheet,
            BrainSmartItem.review_status == APPROVED,
        )
        .all()
    )
    if not Rows:
        return None
    return max(Rows, key=lambda Row: VersionOrder(Row.version))


def PublicData(Row: Any) -> dict[str, Any]:
    return json.loads(Row.public_json)


def KeyData(Row: Any) -> dict[str, Any]:
    return json.loads(Row.key_json)
