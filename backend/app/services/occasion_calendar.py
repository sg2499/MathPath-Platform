"""What each festival is: its name, its wishes and the dates it is planned for
(2026-12-25, Shailesh). Its look (cut scene, pictures, greeting) is in the
frontend, lib/occasions.ts, with the same dates for the sign-in page."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date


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
    looks: tuple[int, ...]  # the years (of its main day) that have a look of their own


# The dates each festival is planned for. An admin can change them, and the
# wishes, under Users > Festivals (occasion_schedule.py); these are what
# "Reset To Planned" goes back to, and what the sign-in page falls back on.
# Shailesh, 25 and 26 Dec: Christmas stays until the 29th, belated from the
# 26th; the New Year look takes over from the 30th and stays until 7 January.
# And, 26 Dec: every calendar year gets new visuals, so a festival is only on in
# a year whose look has been made; last year's never comes back by itself.
# The same dates and years are in frontend/lib/occasions.ts for the sign-in
# page; a test keeps them equal.
CALENDAR: tuple[Slot, ...] = (
    Slot((12, 25), 1, 0, 4, CHRISTMAS, (2026,)),
    Slot((1, 1), 7, 2, 0, NEW_YEAR, (2027,)),
)

# One file on the server turns every occasion off at once, on the sign-in pages
# too, without a release or a restart; deleting it brings them back.
OFF_FILE = os.environ.get("OCCASIONS_OFF_FILE", "/home/ubuntu/occasions-off")



LAST_YEAR = 2028  # how far ahead the plan goes


@dataclass(frozen=True)
class Planned:
    """A festival whose look for that year is still to be made. first is None
    until the year's date has been checked."""

    name: str
    year: int
    first: date | None = None
    last: date | None = None
    moon: bool = False  # follows the sighting of the moon


def _On(Year: int, *Rows: tuple[str, str]) -> tuple[Planned, ...]:
    """("Holi", "3-22 3-23"): month-day, and a last day where it runs on. (m) by the moon."""
    Out = []
    for Name, Days in Rows:
        Dates = [date(Year, *map(int, Each.split("-"))) for Each in Days.replace("(m)", "").split()]
        Out.append(Planned(Name, Year, Dates[0], Dates[-1], "(m)" in Days))
    return tuple(Out)


# The rest of the plan, year by year, so all of it can be seen on the admin
# page. A festival leaves this list and joins CALENDAR when its look is made.
COMING: tuple[Planned, ...] = (
    *_On(
        2027,
        ("Youth Day", "1-12"),
        ("Makar Sankranti", "1-14"),
        ("Guru Gobind Singh Jayanti", "1-15"),
        ("Netaji Jayanti", "1-23"),
        ("Republic Day", "1-26"),
        ("Martyrs' Day", "1-30"),
        ("Lunar New Year", "2-6"),
        ("Saraswati Puja", "2-11"),
        ("Bhasha Dibas", "2-21"),
        ("Science Day", "2-28"),
        ("Maha Shivratri", "3-6"),
        ("Women's Day", "3-8"),
        ("Eid-ul-Fitr", "3-10 (m)"),
        ("Pi Day", "3-14"),
        ("Dol And Holi", "3-22 3-23"),
        ("Good Friday", "3-26"),
        ("Easter", "3-28"),
        ("Ugadi And Gudi Padwa", "4-7"),
        ("Baisakhi And Vishu", "4-14"),
        ("Poila Boishakh", "4-15"),
        ("Mahavir Jayanti", "4-19"),
        ("Earth Day", "4-22"),
        ("May Day", "5-1"),
        ("Rabindra Jayanti", "5-9"),
        ("Eid-ul-Zuha", "5-17 (m)"),
        ("Buddha Purnima", "5-20"),
        ("Environment Day", "6-5"),
        ("Muharram", "6-16 (m)"),
        ("Father's Day", "6-20"),
        ("Yoga Day", "6-21"),
        ("Rath Yatra", "7-5"),
        ("Guru Purnima", "7-18"),
        ("Friendship Day", "8-1"),
        ("Independence Day", "8-15"),
        ("Raksha Bandhan", "8-17"),
        ("Janmashtami", "8-25"),
        ("Ganesh Chaturthi", "9-4"),
        ("Teachers' Day", "9-5"),
        ("Onam", "9-12"),
        ("Vishwakarma Puja", "9-17"),
        ("Mahalaya", "9-29"),
        ("Gandhi Jayanti", "10-2"),
        ("Durga Puja", "10-5 10-10"),
        ("Lakshmi Puja", "10-15"),
        ("Kali Puja And Diwali", "10-27 10-31"),
        ("Chhath", "11-4"),
        ("Jagaddhatri Puja", "11-7"),
        ("Guru Nanak Jayanti And Children's Day", "11-14"),
        ("Birsa Munda Jayanti", "11-15"),
        ("Constitution Day", "11-26"),
        ("Mathematics Day", "12-22"),
    ),
    # 2028: the days that fall on the same date every year, or by a plain rule
    *_On(
        2028,
        ("Youth Day", "1-12"),
        ("Netaji Jayanti", "1-23"),
        ("Republic Day", "1-26"),
        ("Martyrs' Day", "1-30"),
        ("Bhasha Dibas", "2-21"),
        ("Science Day", "2-28"),
        ("Women's Day", "3-8"),
        ("Pi Day", "3-14"),
        ("Good Friday", "4-14"),
        ("Easter", "4-16"),
        ("Earth Day", "4-22"),
        ("May Day", "5-1"),
        ("Environment Day", "6-5"),
        ("Father's Day", "6-18"),
        ("Yoga Day", "6-21"),
        ("Friendship Day", "8-6"),
        ("Independence Day", "8-15"),
        ("Teachers' Day", "9-5"),
        ("Gandhi Jayanti", "10-2"),
        ("Children's Day", "11-14"),
        ("Birsa Munda Jayanti", "11-15"),
        ("Constitution Day", "11-26"),
        ("Mathematics Day", "12-22"),
    ),
    # and those whose 2028 date is still to be checked against the almanac
    *(
        Planned(Name, 2028)
        for Name in (
            "Makar Sankranti",
            "Guru Gobind Singh Jayanti",
            "Lunar New Year",
            "Saraswati Puja",
            "Maha Shivratri",
            "Eid-ul-Fitr",
            "Dol And Holi",
            "Ugadi And Gudi Padwa",
            "Baisakhi And Vishu",
            "Poila Boishakh",
            "Mahavir Jayanti",
            "Rabindra Jayanti",
            "Eid-ul-Zuha",
            "Buddha Purnima",
            "Muharram",
            "Rath Yatra",
            "Guru Purnima",
            "Raksha Bandhan",
            "Janmashtami",
            "Ganesh Chaturthi",
            "Onam",
            "Vishwakarma Puja",
            "Mahalaya",
            "Durga Puja",
            "Lakshmi Puja",
            "Kali Puja And Diwali",
            "Chhath",
            "Jagaddhatri Puja",
            "Guru Nanak Jayanti",
        )
    ),
)
