from datetime import datetime

import pytest

from app.store import LEFT, RIGHT, Store, day_key, period_of


def test_period_format():
    assert period_of(datetime(2026, 12, 18, 17, 5, 9)) == "261218-1700-1800"
    assert period_of(datetime(2026, 12, 18, 23, 59)) == "261218-2300-0000"
    assert period_of(datetime(2026, 1, 2, 0, 0)) == "260102-0000-0100"


def test_day_key():
    assert day_key("2026-12-18") == "261218"
    assert day_key(datetime(2027, 3, 4)) == "270304"


def test_counts_and_quiet_hours(tmp_path):
    s = Store(str(tmp_path / "c.db"))
    s.ensure("261218-1600-1700")  # quiet hour still gets a row
    s.add("261218-1700-1800", RIGHT)
    s.add("261218-1700-1800", RIGHT)
    s.add("261218-1700-1800", LEFT)
    assert s.rows() == [
        {"period": "261218-1600-1700", RIGHT: 0, LEFT: 0, "total": 0},
        {"period": "261218-1700-1800", RIGHT: 2, LEFT: 1, "total": 3},
    ]


def test_day_range(tmp_path):
    s = Store(str(tmp_path / "c.db"))
    for p in ("261217-2300-0000", "261218-0000-0100", "261218-2300-0000", "261219-0000-0100"):
        s.add(p, LEFT)
    assert [r["period"] for r in s.rows("261218", "261218")] == ["261218-0000-0100", "261218-2300-0000"]
    assert len(s.rows("261218")) == 3
    assert len(s.rows(None, "261217")) == 1


def test_csv(tmp_path):
    s = Store(str(tmp_path / "c.db"))
    s.add("261218-1700-1800", RIGHT)
    assert s.csv() == "period,to_reading_road,to_basingbourne_park,total\n261218-1700-1800,1,0,1\n"


def test_bad_direction(tmp_path):
    with pytest.raises(ValueError):
        Store(str(tmp_path / "c.db")).add("261218-1700-1800", "sideways")


def test_survives_restart(tmp_path):
    Store(str(tmp_path / "c.db")).add("261218-1700-1800", RIGHT)
    assert Store(str(tmp_path / "c.db")).rows()[0]["total"] == 1


def test_vehicle_records_and_csv(tmp_path):
    s = Store(str(tmp_path / "c.db"))
    ts = datetime(2026, 12, 20, 10, 15, 0).timestamp()
    s.add_vehicle(ts, RIGHT, "day", 31.4, "ok", 4.2)
    s.add_vehicle(ts + 60, LEFT, "night", None, "night", None)
    rows = s.vehicles("261220", "261220")
    assert [r["direction"] for r in rows] == [RIGHT, LEFT]
    assert rows[0]["period"] == "261220-1000-1100" and rows[0]["speed_mph"] == 31.4
    lines = s.vehicles_csv().strip().splitlines()
    assert lines[0] == "time,direction,mode,speed_mph,band,quality,gap_s"
    assert lines[1] == "2026-12-20 10:15:00,to_reading_road,day,31.4,on,ok,4.2"
    assert lines[2] == "2026-12-20 10:16:00,to_basingbourne_park,night,,unmeasured,night,"
    with pytest.raises(ValueError):
        s.add_vehicle(ts, "sideways", "day", None, "short", None)


def test_settings(tmp_path):
    s = Store(str(tmp_path / "c.db"))
    assert s.get_setting("road", "none") == "none"
    s.set_setting("road", [[1, 2], [3, 4]])
    assert s.get_setting("road") == [[1, 2], [3, 4]]
    s.set_setting("road", None)
    assert s.get_setting("road") is None
