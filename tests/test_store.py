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
    s.add_vehicle(ts, RIGHT, "day", 31.4, "ok", 4.2, kind="car")
    s.add_vehicle(ts + 60, LEFT, "night", None, "night", None)
    rows = s.vehicles("261220", "261220")
    assert [r["direction"] for r in rows] == [RIGHT, LEFT]
    assert rows[0]["period"] == "261220-1000-1100" and rows[0]["speed_mph"] == 31.4
    lines = s.vehicles_csv().strip().splitlines()
    assert lines[0] == ("time,direction,mode,kind,speed_mph,band,quality,gap_s,px_width,length_m,wheelbase_m,"
                        "parked_car,motion,change_mph_s,entry_mph,exit_mph,linkway,change_raw,change_se")
    assert lines[1] == "2026-12-20 10:15:00,to_reading_road,day,car,31.4,on,ok,4.2,,,,,,,,,,,"
    assert lines[2] == "2026-12-20 10:16:00,to_basingbourne_park,night,,,unmeasured,night,,,,,,,,,,,,"
    with pytest.raises(ValueError):
        s.add_vehicle(ts, "sideways", "day", None, "short", None)


def test_settings(tmp_path):
    s = Store(str(tmp_path / "c.db"))
    assert s.get_setting("road", "none") == "none"
    s.set_setting("road", [[1, 2], [3, 4]])
    assert s.get_setting("road") == [[1, 2], [3, 4]]
    s.set_setting("road", None)
    assert s.get_setting("road") is None


def test_old_database_gets_new_columns(tmp_path):
    import sqlite3
    path = str(tmp_path / "old.db")
    db = sqlite3.connect(path)
    db.execute("""CREATE TABLE vehicles (id INTEGER PRIMARY KEY, ts REAL NOT NULL, period TEXT NOT NULL,
                  direction TEXT NOT NULL, mode TEXT NOT NULL, speed_mph REAL, quality TEXT NOT NULL, gap_s REAL)""")
    db.execute("INSERT INTO vehicles (ts, period, direction, mode, speed_mph, quality) VALUES (1, '261220-1000-1100', 'to_reading_road', 'day', 20, 'ok')")
    db.commit(); db.close()
    s = Store(path)
    assert s.vehicles()[0]["speed_mph"] == 20 and s.vehicles()[0]["length_m"] is None


def test_recalculate_tracks(tmp_path):
    s = Store(str(tmp_path / "c.db"))
    ts = datetime(2026, 12, 20, 10, 15).timestamp()
    s.add_vehicle(ts, RIGHT, "day", 15.0, "ok", None, 120.0, 2.1, {"t0": ts, "f": [[0, 100, 220, 180]]}, "car")
    s.add_vehicle(ts + 5, LEFT, "night", None, "night", None)  # no track: left alone
    s.add_vehicle(ts + 9, RIGHT, "day", 15.0, "ok", None, 120.0, 2.1, {"t0": ts, "f": [[0, 100, 220, 180]]},
                  "car", [[100, 180], [200, 170]], 2.4)
    n = s.recalculate(lambda track, wheels, direction, parked: {
        "speed_mph": 30.0, "quality": "ok", "length_m": 4.2, "wheelbase_m": 2.7 if wheels else None,
        "motion": "slowing" if direction == RIGHT else None})
    rows = s.vehicles()
    assert n == 2 and rows[0]["speed_mph"] == 30.0 and rows[0]["length_m"] == 4.2
    assert rows[1]["quality"] == "night"
    assert s.recent_lengths() == [4.2, 4.2]
    assert rows[0]["wheelbase_m"] is None and rows[2]["wheelbase_m"] == 2.7
    assert s.recent_wheelbases() == [2.7]


def test_parked_and_motion_columns_and_blocked(tmp_path):
    s = Store(str(tmp_path / "c.db"))
    ts = datetime(2026, 12, 20, 14, 0).timestamp()
    m = {"change_raw": -5.0, "change_mph_s": -4.0, "change_se": 1.0, "entry_mph": 22.0, "exit_mph": 14.0,
         "motion": "slowing", "linkway": "into Linkway"}
    s.add_vehicle(ts, RIGHT, "day", 18.0, "ok", None, track={"t0": ts, "f": [[0, 1, 2, 3]]}, parked=False, motion=m)
    s.add_vehicle(ts + 5, LEFT, "day", 12.0, "ok", None, parked=True)
    r = s.vehicles()
    assert r[0]["parked"] == 0 and r[0]["motion"] == "slowing" and r[0]["linkway"] == "into Linkway"
    assert r[1]["parked"] == 1 and r[1]["motion"] is None
    line = s.vehicles_csv().splitlines()[1]
    assert line.endswith(",no,slowing,-4.0,22.0,14.0,into Linkway,-5.0,1.0")
    assert s.recent_day_vehicles()[0]["change_raw"] == -5.0
    assert [i for i, _, _ in s.day_tracks([1, 2])] == [1]   # the second has no track
    s.add_blocked(ts - 600, ts + 60)
    s.add_blocked(ts + 86400 * 3, ts + 86400 * 3 + 60)
    assert s.blocked("261220", "261220") == [(ts - 600, ts + 60)]
