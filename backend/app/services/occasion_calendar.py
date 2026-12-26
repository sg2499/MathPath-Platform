"""What each festival is: its name, its wishes and the dates it is planned for
(2026-12-25, Shailesh). Its look (cut scene, pictures, greeting) is in the
frontend, lib/occasions.ts, with the same dates for the sign-in page."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Occasion:
    key: str
    name: str  # what an admin calls it
    title: str
    wishes: dict[str, str]  # STUDENT / TEACHER / ADMIN
    belated: dict[str, str]  # the days after the main day; empty: the same wishes go on


CHRISTMAS = Occasion(
    key="christmas",
    name="Christmas",
    title="Merry Christmas",
    wishes={
        "STUDENT": "May your days be full of light, laughter and little wonders. Thank you for making MathPath brighter this year.",
        "TEACHER": "Thank you for the patience and care you bring to every class. Wishing you and your family a joyful Christmas.",
        "ADMIN": "Wishing you and everyone at MathPath warmth, joy and a season full of good things.",
    },
    belated={
        "STUDENT": "We hope you had a great Christmas, full of light, laughter and little wonders. Thank you for making MathPath brighter this year.",
        "TEACHER": "We hope you had a joyful Christmas with your family. Thank you for the patience and care you bring to every class.",
        "ADMIN": "We hope you had a wonderful Christmas, full of warmth and joy. Wishing you and everyone at MathPath a lovely end to the year.",
    },
)

NEW_YEAR = Occasion(
    key="new-year",
    name="New Year",
    title="Happy New Year",
    wishes={
        "STUDENT": "{year} is a fresh page. Fill it with brave tries and big smiles.",
        "TEACHER": "Thank you for every child you moved forward this year. Wishing you and your family a bright {year}.",
        "ADMIN": "Here's to a year of growth for every learner at MathPath. Wishing you a bright and happy {year}.",
    },
    belated={},
)


@dataclass(frozen=True)
class Slot:
    """When an occasion is on the platform. before: the days that lead up to it
    (the look grows, no cut scene yet). after: the days its wishes are belated."""

    main: tuple[int, int]  # month, day
    days: int
    before: int
    after: int
    item: Occasion


# The dates each festival is planned for. An admin can change them, and the
# wishes, under Users > Festivals (occasion_schedule.py); these are what
# "Reset To Planned" goes back to, and what the sign-in page falls back on.
# Shailesh, 25 and 26 Dec: Christmas stays until the 29th, belated from the
# 26th; the New Year look takes over from the 30th and stays until 7 January. The same dates are in
# frontend/lib/occasions.ts for the sign-in page; a test keeps them equal.
CALENDAR: tuple[Slot, ...] = (
    Slot((12, 25), 1, 0, 4, CHRISTMAS),
    Slot((1, 1), 7, 2, 0, NEW_YEAR),
)

# One file on the server turns every occasion off at once, on the sign-in pages
# too, without a release or a restart; deleting it brings them back.
OFF_FILE = os.environ.get("OCCASIONS_OFF_FILE", "/home/ubuntu/occasions-off")


# The rest of the year's plan, whose looks are still to be built: shown on the
# admin page so the year is in one place. (m) moon-sighted. Moves up into
# CALENDAR as each look is finished.
COMING: tuple[tuple[str, str, str, bool], ...] = (
    ("Youth Day", "2027-01-12", "2027-01-12", False),
    ("Makar Sankranti", "2027-01-14", "2027-01-14", False),
    ("Guru Gobind Singh Jayanti", "2027-01-15", "2027-01-15", False),
    ("Netaji Jayanti", "2027-01-23", "2027-01-23", False),
    ("Republic Day", "2027-01-26", "2027-01-26", False),
    ("Saraswati Puja", "2027-02-11", "2027-02-11", False),
    ("Maha Shivratri", "2027-03-06", "2027-03-06", False),
    ("Women's Day", "2027-03-08", "2027-03-08", False),
    ("Eid-ul-Fitr", "2027-03-10", "2027-03-10", True),
    ("Pi Day", "2027-03-14", "2027-03-14", False),
    ("Dol And Holi", "2027-03-22", "2027-03-23", False),
    ("Easter", "2027-03-28", "2027-03-28", False),
    ("Ugadi And Gudi Padwa", "2027-04-07", "2027-04-07", False),
    ("Baisakhi And Vishu", "2027-04-14", "2027-04-14", False),
    ("Poila Boishakh", "2027-04-15", "2027-04-15", False),
    ("Rabindra Jayanti", "2027-05-09", "2027-05-09", False),
    ("Eid-ul-Zuha", "2027-05-17", "2027-05-17", True),
    ("Buddha Purnima", "2027-05-20", "2027-05-20", False),
    ("Rath Yatra", "2027-07-05", "2027-07-05", False),
    ("Guru Purnima", "2027-07-18", "2027-07-18", False),
    ("Independence Day", "2027-08-15", "2027-08-15", False),
    ("Raksha Bandhan", "2027-08-17", "2027-08-17", False),
    ("Janmashtami", "2027-08-25", "2027-08-25", False),
    ("Ganesh Chaturthi", "2027-09-04", "2027-09-04", False),
    ("Teachers' Day", "2027-09-05", "2027-09-05", False),
    ("Onam", "2027-09-12", "2027-09-12", False),
    ("Vishwakarma Puja", "2027-09-17", "2027-09-17", False),
    ("Durga Puja", "2027-10-05", "2027-10-10", False),
    ("Lakshmi Puja", "2027-10-15", "2027-10-15", False),
    ("Kali Puja And Diwali", "2027-10-27", "2027-10-31", False),
    ("Chhath", "2027-11-04", "2027-11-04", False),
    ("Jagaddhatri Puja", "2027-11-07", "2027-11-07", False),
    ("Guru Nanak Jayanti And Children's Day", "2027-11-14", "2027-11-14", False),
    ("Mathematics Day", "2027-12-22", "2027-12-22", False),
)
