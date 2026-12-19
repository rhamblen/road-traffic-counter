import importlib
from datetime import datetime

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TC_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TC_AUTOSTART", "0")
    from app import main
    importlib.reload(main)
    with TestClient(main.app) as c:
        yield c


def test_health(client):
    body = client.get("/health").json()
    assert body["server"] == "ok" and body["version"]
    assert body["counter"]["status"] == "off"
    assert body["data_dir"]["status"] == "ok"
    # No model file in tests: reported, but /health still answers
    assert body["model"]["status"] in ("ok", "missing")


def test_live_page(client):
    html = client.get("/").text
    assert "Road traffic counter" in html and "Reading Road" in html and "Basingbourne Park" in html


def test_status_and_download(client):
    from app.store import RIGHT, period_of
    store = client.app.state.store
    now = datetime.now()
    store.add(period_of(now), RIGHT)
    s = client.get("/api/status").json()
    assert s["current"]["total"] == 1 and s["today_total"] == 1

    day = now.strftime("%Y-%m-%d")
    r = client.get(f"/download.csv?start={day}&end={day}")
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    lines = r.text.strip().splitlines()
    assert lines[0] == "period,to_reading_road,to_basingbourne_park,total"
    assert lines[1] == f"{period_of(now)},1,0,1"


def test_bad_date(client):
    assert client.get("/download.csv?start=18/12/2026").status_code == 400


def test_no_picture_yet(client):
    assert client.get("/live.jpg").status_code == 404


def test_plain_rtsp():
    from app.config import plain_rtsp
    assert plain_rtsp("rtsps://192.168.1.50:7441/abcDEF123?enableSrtp") == "rtsp://192.168.1.50:7447/abcDEF123"
    assert plain_rtsp("rtsp://cam.local:554/live") == "rtsp://cam.local:554/live"


def test_stats_page_and_api(client):
    html = client.get("/stats").text
    assert "Daily" in html and "Weekly" in html and "Monthly" in html
    assert len(client.get("/api/stats/day?date=2026-12-18").json()["labels"]) == 24
    assert len(client.get("/api/stats/week").json()["labels"]) == 28
    assert client.get("/api/stats/month?month=2027-02").json()["labels"][-1] == "28"
    assert client.get("/api/stats/day?date=nonsense").status_code == 400


def test_static_files_versioned(client):
    html = client.get("/").text
    assert "/static/app.js?v=" in html and "/static/styles.css?v=" in html
