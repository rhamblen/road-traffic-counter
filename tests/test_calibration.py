import importlib
import math
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app import layout
from app.config import DEFAULT_CROP, DEFAULT_ROAD

PTS = [[120, 200], [390, 140], [130, 160], [385, 84]]
SPEED = {"points": PTS, "ab": 14, "cd": 14, "ac": 6, "bd": 6, "ad": None, "correction_pct": 0}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TC_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TC_AUTOSTART", "0")
    from app import main
    importlib.reload(main)
    with TestClient(main.app) as c:
        yield c


def test_check_road():
    assert layout.check_road([[1, 2], [300, 2], [300, 100]]) == [(1, 2), (300, 2), (300, 100)]
    for bad in ([[1, 2], [3, 4]], [[0, 0], [2000, 0], [10, 10]], [[0, 0], [5, 0], [0, 5]], "x"):
        with pytest.raises(ValueError):
            layout.check_road(bad)


def test_crop_grows_to_take_in_the_road():
    assert layout.crop_for(DEFAULT_ROAD, DEFAULT_CROP) == DEFAULT_CROP  # already inside
    assert layout.crop_for([(600, 300), (900, 250), (900, 320)], DEFAULT_CROP) == (40, 0, 960, 340)


def test_page_starts_uncalibrated_with_env_road(client):
    v = client.get("/api/calibration").json()
    assert v["road_source"] == ".env" and v["road"] == [list(p) for p in DEFAULT_ROAD]
    assert v["calibrated"] is False and v["ticks"] == []
    assert v["night_band"]["learned"] is False and v["night_band"]["ups"] == [50] * 4
    assert client.get("/api/status").json()["counter"]["speed"] == "not calibrated"
    assert "Calibrate" in client.get("/calibrate").text


def test_save_and_reset_road(client):
    road = [[90, 160], [400, 70], [405, 150], [95, 215]]
    v = client.put("/api/calibration/road", json={"road": road}).json()
    assert v["road_source"] == "page" and v["road"] == road
    assert client.app.state.counter.layout.road == [tuple(p) for p in road]
    assert client.put("/api/calibration/road", json={"road": [[1, 1]]}).status_code == 400
    v = client.delete("/api/calibration/road").json()
    assert v["road_source"] == ".env"


def test_save_preview_and_remove_speed(client):
    p = client.post("/api/calibration/preview", json=SPEED).json()
    assert p["ticks"][0]["m"] == 0
    assert client.get("/api/calibration").json()["calibrated"] is False  # preview doesn't save
    v = client.put("/api/calibration/speed", json=SPEED).json()
    assert v["calibrated"] and v["speed"]["ab"] == 14 and v["check"]["error_m"] == 0
    assert client.app.state.counter.layout.calibration is not None
    bad = {**SPEED, "ad": 99}
    assert client.put("/api/calibration/speed", json=bad).status_code == 400
    assert client.put("/api/calibration/speed", json={"points": PTS}).status_code == 400
    assert client.delete("/api/calibration/speed").json()["calibrated"] is False


def test_speed_stats_and_download(client):
    from app.store import LEFT, RIGHT, period_of
    store = client.app.state.store
    now = datetime.now().replace(minute=5)
    for mph, d in [(25, RIGHT), (30, RIGHT), (36, LEFT), (45, LEFT), (None, LEFT)]:
        store.add(period_of(now), d)
        store.add_vehicle(now.timestamp(), d, "day", mph, "ok" if mph else "short", None)
    day = now.strftime("%Y-%m-%d")
    s = client.get(f"/api/speed/day?date={day}").json()
    h = now.hour
    assert s["series"]["total"]["under"][h] == 1 and s["series"]["total"]["unmeasured"][h] == 1
    assert s["series"]["to_basingbourne_park"]["excessive"][h] == 1
    assert s["series"]["total"]["on"][(h + 1) % 24] is None  # hour not recorded: a gap
    tot = s["summary"]["total"]
    assert tot["counts"] == {"under": 1, "on": 1, "over": 1, "excessive": 1, "unmeasured": 1}
    assert tot["average"] == 34.0 and tot["p85"] == 45
    w = client.get(f"/api/speed/week?date={day}").json()
    assert len(w["labels"]) == 7 and w["summary"]["total"]["measured"] == 4
    assert "Speed" in client.get("/speed").text
    r = client.get(f"/download/vehicles.csv?start={day}&end={day}")
    assert r.status_code == 200 and len(r.text.strip().splitlines()) == 6


def test_no_frame_yet(client):
    assert client.get("/frame.jpg").status_code == 404


def test_size_check_and_recalculate(client):
    from app.speed import pack_track
    from app.store import RIGHT
    store = client.app.state.store
    client.put("/api/calibration/speed", json=SPEED)
    ts = datetime.now().timestamp()
    # a car's boxes: 30 frames, moving right 8 px a frame, 120 px wide
    boxes = [(ts + i / 30, 150 + 8 * i, 270 + 8 * i, 190 - 2 * i) for i in range(20)]
    store.set_setting("size_check_since", None)
    for k in range(12):
        store.add_vehicle(ts + k, RIGHT, "day", 1.0, "ok", None, 120, 2.0, pack_track(boxes), "car",
                          [[160, 188], [240, 170]], 2.0)
    store.add_vehicle(ts + 20, RIGHT, "day", 1.0, "ok", None, 300, 9.0, pack_track(boxes), "bus")
    v = client.get("/api/calibration").json()
    assert v["size_check"]["cars"] == 12 and v["size_check"]["median_m"] == 2.0
    assert v["size_check"]["reference_m"] == 2.7
    r = client.post("/api/calibration/recalculate").json()
    assert r["recalculated"] == 13
    cars = store.vehicles()
    assert all(c["speed_mph"] != 1.0 and c["length_m"] != 2.0 for c in cars)
    assert all(c["wheelbase_m"] not in (None, 2.0) for c in cars if c["kind"] == "car")


def test_validation_page_and_api(client):
    from app.store import LEFT, RIGHT
    store = client.app.state.store
    ts = datetime.now().timestamp()
    for k, (d, length, wb) in enumerate([(RIGHT, 4.0, 2.6), (RIGHT, 4.4, 2.8), (LEFT, 3.0, 2.4),
                                         (LEFT, 3.2, 2.5), (RIGHT, 9.5, None)]):
        store.add_vehicle(ts + k, d, "day", 30.0, "ok", None, 150.0, length, None, "car", None, wb)
    store.add_vehicle(ts + 6, RIGHT, "day", 30.0, "ok", None, 300.0, 11.0, None, "bus")
    store.add_vehicle(ts + 7, LEFT, "day", 30.0, "ok", None, 260.0, 7.0, None, "van/lorry")
    store.add_vehicle(ts + 8, LEFT, "day", 30.0, "ok", None, 160.0, 4.0, None)  # no type: left out
    store.add_vehicle(ts + 9, LEFT, "night", None, "night", None)  # no length: left out
    v = client.get("/api/validation?period=today").json()
    s = v["summary"]
    assert s["total"]["length"]["count"] == 5 and s["to_reading_road"]["length"]["median_m"] == 4.4
    assert s["total"]["wheelbase"]["count"] == 4 and s["to_reading_road"]["wheelbase"]["median_m"] == 2.7
    assert s["to_basingbourne_park"]["wheelbase"]["mean_m"] == 2.45
    assert s["to_basingbourne_park"]["wheelbase"]["off_pct"] > 8
    assert sum(v["histogram"]["to_reading_road"]) == 2 and sum(v["histogram"]["to_basingbourne_park"]) == 2
    assert v["histogram"]["to_basingbourne_park"][6] == 1   # 2.4-2.5 m
    assert v["left_out"] == {"van/lorry": 1, "bus": 1, "no type": 1}
    assert len(v["recent"]) == 8 and v["recent"][0]["kind"] is None and v["recent"][3]["length_m"] == 9.5
    assert client.get("/api/validation?period=year").status_code == 400
    assert "Validation" in client.get("/validation").text


def test_size_check_restarts_on_new_points_unless_recalculated(client):
    from app.speed import pack_track
    from app.store import RIGHT
    store = client.app.state.store
    client.put("/api/calibration/speed", json=SPEED)
    assert client.get("/api/calibration").json()["size_since"]  # saving started the check
    store.set_setting("size_check_since", None)                 # as if it had run all along
    old = datetime.now().timestamp() - 3600
    boxes = [(old + i / 30, 150 + 8 * i, 270 + 8 * i, 190 - 2 * i) for i in range(20)]
    for k in range(12):
        store.add_vehicle(old + k, RIGHT, "day", 20.0, "ok", None, 120, 3.0, pack_track(boxes), "car",
                          [[160, 188], [240, 170]], 2.4)
    assert client.get("/api/calibration").json()["size_check"] is not None
    # new points, no recalculation: the old cars no longer count
    v = client.put("/api/calibration/speed", json={**SPEED, "ab": 15, "cd": 15}).json()
    assert v["size_check"] is None and v["size_since"] and v["recalculated"] is None
    assert client.get("/api/validation?period=since").json()["summary"]["total"]["wheelbase"]["count"] == 0
    assert client.get("/api/validation?period=today").json()["summary"]["total"]["wheelbase"]["count"] in (0, 12)
    # reset by hand, then save with recalculation: every stored car re-measured
    client.post("/api/calibration/size-check/reset")
    store.set_setting("size_check_since", None)
    v = client.put("/api/calibration/speed", json={**SPEED, "recalculate": True}).json()
    assert v["recalculated"] == 12 and v["size_check"]["cars"] == 12
    assert client.post("/api/calibration/size-check/reset").json()["size_check"] is None


def test_speed_page_day_night_filter_and_switch_check(client):
    from app.store import LEFT, RIGHT
    store = client.app.state.store
    t = datetime.now().replace(hour=1, minute=0, second=0, microsecond=0).timestamp()
    # a dusk: day cars at ~30 mph, then night cars reading ~27
    for k in range(8):
        store.add_vehicle(t + k * 60, RIGHT, "day", 30.0 + k % 2, "ok", None)
    for k in range(8):
        store.add_vehicle(t + 600 + k * 60, LEFT, "night", 27.0 + k % 2, "ok", None)
    today = datetime.now().strftime("%Y-%m-%d")
    for mode, n in (("all", 16), ("day", 8), ("night", 8)):
        d = client.get(f"/api/speed/day?date={today}&mode={mode}").json()
        assert d["summary"]["total"]["measured"] == n and d["mode"] == mode
    assert client.get("/api/speed/day?mode=dusk").status_code == 400
    w = client.get("/api/validation/switches").json()
    assert len(w["switches"]) == 1
    s = w["switches"][0]
    assert s["kind"] == "dusk" and s["day_mph"] == 30.5 and s["night_mph"] == 27.5
    assert s["night_off_pct"] == -9.8 and w["suggested_night_pct"] is None


def test_night_vehicles_are_recalculated(client):
    from app.speed import pack_night
    from app.store import RIGHT
    store = client.app.state.store
    client.put("/api/calibration/speed", json=SPEED)
    t = datetime.now().timestamp()
    light = [(t + i / 30, 150 + 10 * i, 120 - 2 * i) for i in range(20)]
    store.add_vehicle(t, RIGHT, "night", None, "night", None, track=pack_night([light]))
    r = client.put("/api/calibration/speed", json={**SPEED, "recalculate": True}).json()
    assert r["recalculated"] == 1
    v = store.vehicles()[0]
    assert v["mode"] == "night" and v["quality"] in ("ok", "noisy", "short")
    assert v["length_m"] is None and v["wheelbase_m"] is None


def test_steady_drive_past_pick_and_speed_page(client):
    from app.speed import pack_track
    from app.store import LEFT, RIGHT
    store = client.app.state.store
    client.put("/api/calibration/speed", json=SPEED)
    ts = datetime.now().timestamp()
    right = [(ts + i / 30, 150 + 8 * i, 270 + 8 * i, 190 - 2 * i) for i in range(20)]
    left = [(ts + i / 30, 310 - 8 * i, 430 - 8 * i, 150 + 2 * i) for i in range(20)]
    store.add_vehicle(ts, RIGHT, "day", 20.0, "ok", None, track=pack_track(right), kind="car", parked=False)
    store.add_vehicle(ts + 5, LEFT, "day", 20.0, "ok", None, track=pack_track(left), kind="car", parked=True)
    client.post("/api/calibration/recalculate")
    assert all(c["motion"] == "unclear" and c["change_raw"] is not None for c in store.vehicles())
    v = client.get("/api/calibration").json()
    assert v["steady"]["to_reading_road"]["mph_s"] is None and len(v["recent"]) == 2
    first = [r for r in v["recent"] if r["direction"] == RIGHT][0]["id"]
    r = client.put("/api/calibration/steady", json={"add": first})
    assert r.status_code == 200 and r.json()["recalculated"] == 2
    st = r.json()["steady"]
    assert st["to_reading_road"]["mph_s"] is not None and st["to_basingbourne_park"]["mph_s"] is None
    cars = store.vehicles()
    assert cars[0]["motion"] == "steady" and abs(cars[0]["change_mph_s"]) < 0.01   # itself
    assert cars[1]["motion"] == "unclear" and cars[1]["change_mph_s"] is None      # no drive-past that way
    assert client.put("/api/calibration/steady", json={"add": 999}).status_code == 400
    r = client.put("/api/calibration/steady", json={"clear": RIGHT}).json()
    assert r["steady"]["to_reading_road"]["cars"] == []
    # Speed page: road filter and movement counts
    store.add_blocked(ts - 60, ts + 60)
    d = client.get("/api/speed/day?road=parked").json()
    assert d["summary"]["total"]["parked"] == 1 and d["summary"]["total"]["counts"]["under"] == 1
    assert len(d["blocked"]) == 1 and d["road"] == "parked"
    d = client.get("/api/speed/day?road=clear&mode=day").json()
    assert d["summary"]["total"]["motion"]["unclear"] == 1
    # Car-by-car graph: one entry per timed vehicle, time of day in seconds, spells clipped to the day
    d = client.get("/api/speed/day").json()
    assert len(d["cars"]) == 2 and {c["dir"] for c in d["cars"]} == {RIGHT, LEFT}
    assert all(0 <= c["t"] < 86400 and c["mph"] is not None and "motion" in c for c in d["cars"])
    assert d["cars"][1]["parked"] == 1
    assert len(d["blocked_spans"]) == 1 and all(0 <= t <= 86400 for t in d["blocked_spans"][0])
    assert client.get("/api/speed/day?road=sideways").status_code == 400
    assert client.get("/calibrate").status_code == 200 and client.get("/speed").status_code == 200
