from datetime import date

import pytest

from app import stats
from app.store import LEFT, RIGHT, Store


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "c.db"))
    # Thursday 17 Dec 2026: quiet 07:00 hour, 3 vehicles 08:00, 1 at 23:00
    s.ensure("261217-0700-0800")
    for d in (RIGHT, RIGHT, LEFT):
        s.add("261217-0800-0900", d)
    s.add("261217-2300-0000", LEFT)
    # Friday 18 Dec: 2 vehicles 17:00
    s.add("261218-1700-1800", RIGHT)
    s.add("261218-1700-1800", LEFT)
    yield s
    s.close()


def test_day_by_hour(store):
    d = stats.day(store, date(2026, 12, 17))
    assert len(d["labels"]) == 24 and d["labels"][0] == "00"
    t = d["series"]["total"]
    assert t[7] == 0            # quiet but recorded: a zero bar
    assert t[8] == 3 and t[23] == 1
    assert t[0] is None         # not recorded: a gap
    assert d["series"][RIGHT][8] == 2 and d["series"][LEFT][8] == 1
    assert d["prev"] == "2026-12-16" and d["next"] == "2026-12-18"
    assert d["tips"][23] == "23:00–00:00"


def test_week_in_six_hour_blocks_from_monday(store):
    w = stats.week(store, date(2026, 12, 18))  # a Friday
    assert w["date"] == "2026-12-14"           # its Monday
    assert len(w["labels"]) == 28 and w["labels"][0] == "Mon" and w["labels"][1] == ""
    t = w["series"]["total"]
    thu = 3 * 4                                 # Thursday's first block
    assert t[thu + 1] == 3                      # 06–12: the 07 (0) and 08 (3) hours
    assert t[thu + 3] == 1                      # 18–24
    assert t[thu + 0] is None                   # 00–06 not recorded
    assert t[4 * 4 + 2] == 2                    # Friday 12–18
    assert w["tips"][thu + 1] == "Thu 17 Dec 06:00–12:00"
    assert w["prev"] == "2026-12-07" and w["next"] == "2026-12-21"


def test_month_by_day(store):
    m = stats.month(store, date(2026, 12, 5))
    assert m["date"] == "2026-12" and len(m["labels"]) == 31
    t = m["series"]["total"]
    assert t[16] == 4 and t[17] == 2 and t[0] is None
    assert m["series"][RIGHT][16] == 2 and m["series"][LEFT][16] == 2
    assert m["prev"] == "2026-11" and m["next"] == "2027-01"


def test_parse():
    assert stats.parse_day("2026-12-18") == date(2026, 12, 18)
    assert stats.parse_month("2027-02") == date(2027, 2, 1)
    with pytest.raises(ValueError):
        stats.parse_day("18/12/2026")


def test_month_marks_weekends_and_bank_holidays(store):
    m = stats.month(store, date(2026, 12, 1))
    off = m["offday"]
    assert off[4] and off[5]          # Sat 5, Sun 6 December
    assert not off[0]                 # Tue 1 December
    assert off[24] and off[27]        # Christmas Day (Fri), Boxing Day observed (Mon 28)
    assert "Christmas Day" in m["tips"][24]
    assert stats.bank_holidays(2027)[date(2027, 3, 29)] == "Easter Monday"
