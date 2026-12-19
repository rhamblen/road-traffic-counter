"""Chart data for the Stats page, built from the hourly table.

Each function returns buckets with all three counts, so the page can switch between the
total and either direction without asking again. A bucket with no recorded hours (the
counter wasn't running) is None rather than 0, so the chart can show it as a gap.
"""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta

import holidays

from .store import LEFT, RIGHT, Store

KEYS = ("total", RIGHT, LEFT)
BLOCK_HOURS = 6  # the weekly chart's segments: 00–06, 06–12, 12–18, 18–24
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def bank_holidays(year: int) -> dict[date, str]:
    """England's bank holidays (the counter is in Reading), worked out offline. One-off
    holidays arrive with updates to the holidays package."""
    return dict(holidays.country_holidays("GB", subdiv="ENG", years=year))


def parse_day(value: str | None) -> date:
    """YYYY-MM-DD (from an <input type=date>), or today."""
    return datetime.strptime(value, "%Y-%m-%d").date() if value else date.today()


def parse_month(value: str | None) -> date:
    """YYYY-MM (from an <input type=month>), or this month. Returns the 1st."""
    return datetime.strptime(value, "%Y-%m").date() if value else date.today().replace(day=1)


def _hours(store: Store, first: date, last: date) -> dict[tuple[date, int], dict]:
    """(day, hour) -> row, for the days first..last inclusive."""
    out = {}
    for r in store.rows(f"{first:%y%m%d}", f"{last:%y%m%d}"):
        day = datetime.strptime(r["period"][:6], "%y%m%d").date()
        out[(day, int(r["period"][7:9]))] = r
    return out


def _bucket(rows: list[dict]) -> dict:
    if not rows:
        return {k: None for k in KEYS}
    return {k: sum(r[k] for r in rows) for k in KEYS}


def _series(buckets: list[dict]) -> dict:
    return {k: [b[k] for b in buckets] for k in KEYS}


def day(store: Store, d: date) -> dict:
    hours = _hours(store, d, d)
    buckets = [_bucket([hours[(d, h)]] if (d, h) in hours else []) for h in range(24)]
    return {
        "title": f"{d:%A %d %B %Y}",
        "date": f"{d:%Y-%m-%d}",
        "prev": f"{d - timedelta(days=1):%Y-%m-%d}",
        "next": f"{d + timedelta(days=1):%Y-%m-%d}",
        "labels": [f"{h:02d}" for h in range(24)],
        "tips": [f"{h:02d}:00–{(h + 1) % 24:02d}:00" for h in range(24)],
        "series": _series(buckets),
    }


def week(store: Store, d: date) -> dict:
    monday = d - timedelta(days=d.weekday())
    sunday = monday + timedelta(days=6)
    hours = _hours(store, monday, sunday)
    buckets, labels, tips = [], [], []
    for i in range(7):
        day_ = monday + timedelta(days=i)
        for b in range(0, 24, BLOCK_HOURS):
            rows = [hours[(day_, h)] for h in range(b, b + BLOCK_HOURS) if (day_, h) in hours]
            buckets.append(_bucket(rows))
            labels.append(DAYS[i] if b == 0 else "")
            tips.append(f"{DAYS[i]} {day_:%d %b} {b:02d}:00–{(b + BLOCK_HOURS) % 24:02d}:00")
    return {
        "title": f"Week of Monday {monday:%d %B %Y}",
        "group": 24 // BLOCK_HOURS,  # bars per day: a midnight line between days
        "mid": 12 // BLOCK_HOURS,    # and a midday line before this bar of each day
        "date": f"{monday:%Y-%m-%d}",
        "prev": f"{monday - timedelta(days=7):%Y-%m-%d}",
        "next": f"{monday + timedelta(days=7):%Y-%m-%d}",
        "labels": labels,
        "tips": tips,
        "series": _series(buckets),
    }


def month(store: Store, first: date) -> dict:
    first = first.replace(day=1)
    n = calendar.monthrange(first.year, first.month)[1]
    last = first.replace(day=n)
    hours = _hours(store, first, last)
    bank = bank_holidays(first.year)
    buckets, labels, tips, offdays = [], [], [], []
    for i in range(n):
        day_ = first + timedelta(days=i)
        buckets.append(_bucket([hours[(day_, h)] for h in range(24) if (day_, h) in hours]))
        labels.append(str(day_.day))
        name = bank.get(day_)
        tips.append(f"{DAYS[day_.weekday()]} {day_:%d %B}" + (f" · {name}" if name else ""))
        # Weekends and bank holidays are shaded differently on the chart
        offdays.append(day_.weekday() >= 5 or name is not None)
    prev = (first - timedelta(days=1)).replace(day=1)
    nxt = last + timedelta(days=1)
    return {
        "title": f"{first:%B %Y}",
        "date": f"{first:%Y-%m}",
        "prev": f"{prev:%Y-%m}",
        "next": f"{nxt:%Y-%m}",
        "labels": labels,
        "tips": tips,
        "offday": offdays,
        "series": _series(buckets),
    }
