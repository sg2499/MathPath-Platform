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
        "STUDENT": "One bead moved, and a whole new year began. Big dreams work the same way: one brave step, then another. Make {year} the year you amaze yourself.",
        "TEACHER": "Behind every child who now says \u201cI can\u201d stands a teacher who never stopped believing. May {year} bring back to you all the light you give.",
        "ADMIN": "Every confident child at MathPath began with someone who believed in them. In {year}, let's dream bigger, reach further and light up many more young minds.",
    },
    belated={},
)


# The January festivals of 2027 (Shailesh, 29 Dec: "go ahead with the january
# festivals"). The words in the student's Youth Day wish are Vivekananda's
# rendering of a line of the Katha Upanishad.
YOUTH_DAY_2027 = Occasion(
    key="youth-day",
    name="Youth Day",
    title="Happy Youth Day",
    wishes={
        "STUDENT": "\u201cArise, awake, and stop not till the goal is reached.\u201d Swami Vivekananda believed in the young, and we believe in you. Dream big. Begin today.",
        "TEACHER": "Swami Vivekananda said that all power is within us. Thank you for helping every child find theirs, one patient day at a time. Happy Youth Day!",
        "ADMIN": "Strength, courage, belief: Swami Vivekananda saw them in every young heart. At MathPath, you help them shine. Happy Youth Day!",
    },
    belated={},
)

MAKAR_SANKRANTI_2027 = Occasion(
    key="makar-sankranti",
    name="Makar Sankranti",
    title="Happy Makar Sankranti",
    wishes={
        "STUDENT": "Kites rise highest against the wind, and so will you. Hold on, keep climbing, let your ideas fly. Happy Sankranti, Pongal and Poush Parbon!",
        "TEACHER": "You give every child a string to hold and a sky to climb. May this harvest return all you have sown. Happy Sankranti, Pongal and Poush Parbon!",
        "ADMIN": "What we plant with patience, we harvest with joy. Here's to every young mind rising at MathPath. Happy Sankranti, Pongal and Poush Parbon!",
    },
    belated={},
)

GURU_GOBIND_SINGH_2027 = Occasion(
    key="guru-gobind-singh",
    name="Guru Gobind Singh Jayanti",
    title="Happy Gurpurab",
    wishes={
        "STUDENT": "One small lamp is enough to begin. May courage, kindness and wisdom light every step you take this Guru Gobind Singh Jayanti.",
        "TEACHER": "A lamp loses nothing by lighting another. Thank you for lighting so many. May this Guru Gobind Singh Jayanti bring you courage, peace and joy.",
        "ADMIN": "Fearless in learning, gentle in strength. May this Guru Gobind Singh Jayanti fill everyone at MathPath with courage, wisdom and light.",
    },
    belated={},
)

NETAJI_JAYANTI_2027 = Occasion(
    key="netaji-jayanti",
    name="Netaji Jayanti",
    title="Netaji Jayanti",
    wishes={
        "STUDENT": "Every great march begins with one brave step. Take yours today, keep going, and others will follow your light. Jai Hind!",
        "TEACHER": "You carry the lamp a whole generation walks by. Thank you for every child who found their courage beside you. Jai Hind!",
        "ADMIN": "Courage is a lamp that lights a thousand more. We salute Netaji Subhas Chandra Bose, and all who lead the way at MathPath. Jai Hind!",
    },
    belated={},
)

# Shailesh, 1 Jan: "okay then go ahead with the next task". The three colours are
# petals here, never in bands: no flag, wheel, emblem or map (Emblems and Names Act, 1950).
REPUBLIC_DAY_2027 = Occasion(
    key="republic-day",
    name="Republic Day",
    title="Happy Republic Day",
    wishes={
        "STUDENT": "One line, written with courage, became the road a whole nation walks. Write yours today.",
        "TEACHER": "A nation is built one confident child at a time, and you build it every single day. Thank you for the courage you teach.",
        "ADMIN": "Great nations begin as great ideas that someone dared to write down. Here's to every young mind we help dream bigger.",
    },
    belated={},
)


@dataclass(frozen=True)
class Slot:
    """One festival in one year. before: the days that lead up to it (the look
    grows, no cut scene yet). after: the days its wishes are belated. opens:
    its cut scene opens by itself, once for each person; otherwise it waits to
    be played from the dashboard."""

    main: date
    days: int
    before: int
    after: int
    item: Occasion
    opens: bool = True

    @property
    def year(self) -> int:
        return self.main.year


# The dates each festival is planned for, an entry for each year: many move
# from year to year, and every year gets new visuals and new wishes (Shailesh,
# 26 Dec), so nothing of last year's comes back by itself. An admin can change
# the dates and the wishes under Users > Festivals (occasion_schedule.py);
# these are what "Reset To Planned" goes back to, and what the sign-in page
# falls back on. The same dates are in frontend/lib/occasions.ts for the
# sign-in page; a test keeps them equal.
#
# Christmas stays until the 29th, belated from the 26th; the New Year look
# takes over from the 30th and stays until 7 January (Shailesh, 25 and 26 Dec).
# Makar Sankranti is on the 14th, as in the central government's list (some
# almanacs give the 15th, because the sun changes sign after dark on the 14th).
# Gurpurab is kept calm: its scene does not open by itself, which also keeps
# scenes from opening on two days running.
CALENDAR: tuple[Slot, ...] = (
    Slot(date(2026, 12, 25), 1, 0, 4, CHRISTMAS),
    Slot(date(2027, 1, 1), 7, 2, 0, NEW_YEAR),
    Slot(date(2027, 1, 12), 1, 1, 0, YOUTH_DAY_2027),
    Slot(date(2027, 1, 14), 1, 1, 0, MAKAR_SANKRANTI_2027),
    Slot(date(2027, 1, 15), 1, 0, 0, GURU_GOBIND_SINGH_2027, opens=False),
    Slot(date(2027, 1, 23), 1, 1, 0, NETAJI_JAYANTI_2027),
    Slot(date(2027, 1, 26), 1, 2, 0, REPUBLIC_DAY_2027),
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
        ("Christmas", "12-25"),
    ),
    # 2028: the days that fall on the same date every year, or by a plain rule
    *_On(
        2028,
        ("New Year", "1-1 1-7"),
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
        ("Christmas", "12-25"),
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
