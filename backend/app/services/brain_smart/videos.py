"""The pack's videos, for staff only (the client's G1: videos are not shown
to students; staff can preview them).

220 portrait MP4s, one for each activity of Lessons 1-4 at every content
level (`lesson_videos/<BAND>/lesson_<n>/Sheet_<s>_<format>.mp4`), plus the
Number Quest video (`videos/18_MM-2_number_quest.mp4`). About 28 MB, kept
out of git: they are unpacked from the pack's zip into BRAIN_SMART_VIDEO_DIR
(default `backend/brain_smart/videos`) on the server. Only files found in
that folder by this index are ever sent; nothing from the address is joined
into a path.
"""
from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.services.brain_smart import levels

DEFAULT_DIR = Path(__file__).resolve().parents[3] / "brain_smart" / "videos"
_SHEET = re.compile(r"^Sheet_(\d)_([a-z0-9_]+)\.mp4$")
_LESSON = re.compile(r"^lesson_(\d{1,3})$")


def Folder() -> Path:
    return Path(os.environ.get("BRAIN_SMART_VIDEO_DIR") or DEFAULT_DIR)


@lru_cache(maxsize=4)
def _Index(Root: str) -> dict[str, Any]:
    Base = Path(Root)
    Clips: dict[tuple[str, int, int], Path] = {}
    Lessons = Base / "lesson_videos"
    if Lessons.is_dir():
        for BandFolder in Lessons.iterdir():
            if not BandFolder.is_dir() or BandFolder.name not in levels.BANDS:
                continue
            for LessonFolder in BandFolder.iterdir():
                Match = _LESSON.match(LessonFolder.name)
                if not LessonFolder.is_dir() or not Match:
                    continue
                for File in LessonFolder.iterdir():
                    Sheet = _SHEET.match(File.name)
                    if File.is_file() and Sheet:
                        Clips[(BandFolder.name, int(Match.group(1)), int(Sheet.group(1)))] = File
    Quest = next(iter(sorted((Base / "videos").glob("*number_quest*.mp4"))), None) if (Base / "videos").is_dir() else None
    return {"clips": Clips, "quest": Quest}


def Index() -> dict[str, Any]:
    return _Index(str(Folder()))


def Library() -> dict[str, Any]:
    Data = Index()
    Bands: dict[str, list[dict[str, Any]]] = {}
    for (Band, Lesson, Sheet), File in sorted(Data["clips"].items(), key=lambda Pair: (levels.BANDS.index(Pair[0][0]), Pair[0][1], Pair[0][2])):
        Format = _SHEET.match(File.name).group(2)
        Bands.setdefault(Band, []).append({"lesson": Lesson, "sheet": Sheet, "format": Format.replace("_", "-"), "bytes": File.stat().st_size})
    return {"available": bool(Data["clips"]), "bands": Bands, "numberQuest": Data["quest"] is not None, "count": len(Data["clips"])}


def Titled(Db, Data: dict[str, Any]) -> dict[str, Any]:
    """The library with each clip's activity title and skill, from the newest
    content version whose activity in that slot matches the clip's format, so
    staff see "Firefly Hunt" rather than a file name. A clip whose slot now
    holds another activity keeps no title (the page falls back to its format)."""
    from app.models.brain_smart import BrainSmartItem
    from app.services.brain_smart.content import VersionOrder

    Clips = [Item for Items in Data.get("bands", {}).values() for Item in Items]
    if not Clips:
        return Data
    Lessons = sorted({Item["lesson"] for Item in Clips})
    Rows = (
        Db.query(BrainSmartItem.band, BrainSmartItem.lesson_number, BrainSmartItem.sheet, BrainSmartItem.format, BrainSmartItem.title, BrainSmartItem.skill, BrainSmartItem.version)
        .filter(BrainSmartItem.lesson_number.in_(Lessons))
        .all()
    )
    Newest: dict[tuple, Any] = {}
    for Row in Rows:
        Key = (Row.band, Row.lesson_number, Row.sheet, (Row.format or "").replace("_", "-"))
        if Key not in Newest or VersionOrder(Row.version) > VersionOrder(Newest[Key].version):
            Newest[Key] = Row
    for Band, Items in Data["bands"].items():
        for Item in Items:
            Row = Newest.get((Band, Item["lesson"], Item["sheet"], Item["format"]))
            Item["title"] = Row.title if Row else None
            Item["skill"] = Row.skill if Row else None
    return Data


def Clip(Band: str, Lesson: int, Sheet: int) -> Path | None:
    return Index()["clips"].get((str(Band), int(Lesson), int(Sheet)))


def Quest() -> Path | None:
    return Index()["quest"]
