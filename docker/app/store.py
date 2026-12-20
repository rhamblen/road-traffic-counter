"""SQLite: the hourly count table, one record per passing vehicle, and settings.

hours: one row per hour, three counts. period is yymmdd-HHMM-HHMM (start and end of the
hour), e.g. 261218-1700-1800.

vehicles (ADR 0006): one row per counted vehicle: when, which way, day or night, its
speed (or why there isn't one), the gap since the previous vehicle going the same way,
its box width (px) and length (m), and its track (box left/right/bottom per frame, JSON)
so speed and length can be worked out again after a new calibration. No pictures, no
number plates.

settings: key -> JSON, for what is set from the web page (road outline, speed
calibration, the learned night band).
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import threading
from datetime import datetime, timedelta

RIGHT = "to_reading_road"        # vehicles moving left-to-right in the picture
LEFT = "to_basingbourne_park"    # vehicles moving right-to-left in the picture
COLUMNS = ["period", RIGHT, LEFT, "total"]
VEHICLE_COLUMNS = ["ts", "period", "direction", "mode", "kind", "speed_mph", "quality", "gap_s", "px_width", "length_m", "wheelbase_m"]
# Columns added after the first release of the vehicles table: added to an existing database
_LATER_COLUMNS = {"px_width": "REAL", "length_m": "REAL", "track": "TEXT", "kind": "TEXT",
                  "wheels": "TEXT", "wheelbase_m": "REAL"}


def period_of(when: datetime) -> str:
    start = when.replace(minute=0, second=0, microsecond=0)
    return f"{start:%y%m%d-%H%M}-{start + timedelta(hours=1):%H%M}"


def day_key(day: datetime | str) -> str:
    """yymmdd for a date or a YYYY-MM-DD string (as sent by an <input type=date>)."""
    if isinstance(day, str):
        day = datetime.strptime(day, "%Y-%m-%d")
    return f"{day:%y%m%d}"


class Store:
    def __init__(self, path: str):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            f"""CREATE TABLE IF NOT EXISTS hours (
                period TEXT PRIMARY KEY,
                {RIGHT} INTEGER NOT NULL DEFAULT 0,
                {LEFT} INTEGER NOT NULL DEFAULT 0,
                total INTEGER NOT NULL DEFAULT 0)"""
        )
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS vehicles (
                id INTEGER PRIMARY KEY,
                ts REAL NOT NULL,
                period TEXT NOT NULL,
                direction TEXT NOT NULL,
                mode TEXT NOT NULL,
                speed_mph REAL,
                quality TEXT NOT NULL,
                gap_s REAL)"""
        )
        have = {r[1] for r in self._db.execute("PRAGMA table_info(vehicles)")}
        for col, kind in _LATER_COLUMNS.items():
            if col not in have:
                self._db.execute(f"ALTER TABLE vehicles ADD COLUMN {col} {kind}")
        self._db.execute("CREATE INDEX IF NOT EXISTS vehicles_period ON vehicles (period)")
        self._db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        self._db.commit()

    def ensure(self, period: str) -> None:
        """Start an hour's row at 0, so quiet hours still appear in the table."""
        with self._lock:
            self._db.execute("INSERT OR IGNORE INTO hours (period) VALUES (?)", (period,))
            self._db.commit()

    def add(self, period: str, direction: str) -> None:
        if direction not in (RIGHT, LEFT):
            raise ValueError(direction)
        with self._lock:
            self._db.execute("INSERT OR IGNORE INTO hours (period) VALUES (?)", (period,))
            self._db.execute(
                f"UPDATE hours SET {direction} = {direction} + 1, total = total + 1 WHERE period = ?",
                (period,),
            )
            self._db.commit()

    def add_vehicle(self, ts: float, direction: str, mode: str, speed_mph: float | None,
                    quality: str, gap_s: float | None, px_width: float | None = None,
                    length_m: float | None = None, track: dict | None = None,
                    kind: str | None = None, wheels: list | None = None,
                    wheelbase_m: float | None = None) -> None:
        """One counted vehicle's record. Call add() as well for the hourly count."""
        if direction not in (RIGHT, LEFT):
            raise ValueError(direction)
        period = period_of(datetime.fromtimestamp(ts))
        with self._lock:
            self._db.execute(
                "INSERT INTO vehicles (ts, period, direction, mode, speed_mph, quality, gap_s,"
                " px_width, length_m, track, kind, wheels, wheelbase_m)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (ts, period, direction, mode, speed_mph, quality, gap_s, px_width, length_m,
                 json.dumps(track, separators=(",", ":")) if track else None, kind,
                 json.dumps(wheels, separators=(",", ":")) if wheels else None, wheelbase_m),
            )
            self._db.commit()

    def recalculate(self, work) -> int:
        """Work out every stored track again: work(track dict, wheels or None) returns the new
        speed_mph, quality, length_m and wheelbase_m. Vehicles without a track (night, or
        before tracks were kept) are left as they are. Returns how many were updated."""
        with self._lock:
            rows = self._db.execute("SELECT id, track, wheels FROM vehicles WHERE track IS NOT NULL").fetchall()
        updates = []
        for vid, track, wheels in rows:
            r = work(json.loads(track), json.loads(wheels) if wheels else None)
            updates.append((r["speed_mph"], r["quality"], r["length_m"], r.get("wheelbase_m"), vid))
        with self._lock:
            self._db.executemany("UPDATE vehicles SET speed_mph = ?, quality = ?, length_m = ?,"
                                 " wheelbase_m = ? WHERE id = ?", updates)
            self._db.commit()
        return len(updates)

    def recent_wheelbases(self, n: int = 200, since: float | None = None) -> list[float]:
        """Wheelbases of the latest n cars (not vans, lorries or buses), for the size check,
        passing at or after `since` (epoch s) if given."""
        with self._lock:
            rows = self._db.execute(
                "SELECT wheelbase_m FROM vehicles WHERE wheelbase_m IS NOT NULL AND kind = 'car'"
                " AND ts >= ? ORDER BY ts DESC LIMIT ?", (since or 0, n)).fetchall()
        return [r[0] for r in rows]

    def recent_lengths(self, n: int = 200, since: float | None = None) -> list[float]:
        """Lengths of the latest n timed cars (not vans, lorries or buses), for the size check,
        passing at or after `since` (epoch s) if given."""
        with self._lock:
            rows = self._db.execute(
                "SELECT length_m FROM vehicles WHERE length_m IS NOT NULL AND quality = 'ok'"
                " AND kind = 'car' AND ts >= ? ORDER BY ts DESC LIMIT ?", (since or 0, n)).fetchall()
        return [r[0] for r in rows]

    def vehicles(self, first_day: str | None = None, last_day: str | None = None) -> list[dict]:
        """Vehicle records between two days inclusive (yymmdd), oldest first."""
        lo = first_day or "000000"
        hi = (last_day or "999999") + "~"
        with self._lock:
            cur = self._db.execute(
                f"SELECT {', '.join(VEHICLE_COLUMNS)} FROM vehicles WHERE period >= ? AND period < ? ORDER BY ts",
                (lo, hi),
            )
            return [dict(zip(VEHICLE_COLUMNS, r)) for r in cur.fetchall()]

    def vehicles_csv(self, first_day: str | None = None, last_day: str | None = None) -> str:
        from .speed import band_of

        out = io.StringIO()
        w = csv.writer(out, lineterminator="\n")
        w.writerow(["time", "direction", "mode", "kind", "speed_mph", "band", "quality", "gap_s",
                    "px_width", "length_m", "wheelbase_m"])
        blank = lambda v: "" if v is None else v  # noqa: E731
        for r in self.vehicles(first_day, last_day):
            w.writerow([datetime.fromtimestamp(r["ts"]).strftime("%Y-%m-%d %H:%M:%S"), r["direction"],
                        r["mode"], blank(r["kind"]), blank(r["speed_mph"]), band_of(r["speed_mph"]), r["quality"],
                        "" if r["gap_s"] is None else round(r["gap_s"], 1),
                        blank(r["px_width"]), blank(r["length_m"]), blank(r["wheelbase_m"])])
        return out.getvalue()

    def get_setting(self, key: str, default=None):
        with self._lock:
            row = self._db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key: str, value) -> None:
        with self._lock:
            if value is None:
                self._db.execute("DELETE FROM settings WHERE key = ?", (key,))
            else:
                self._db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                                 (key, json.dumps(value)))
            self._db.commit()

    def rows(self, first_day: str | None = None, last_day: str | None = None) -> list[dict]:
        """Hours between two days inclusive (yymmdd), oldest first."""
        lo = first_day or "000000"
        hi = (last_day or "999999") + "~"  # '~' sorts after any "-HHMM-HHMM" suffix
        with self._lock:
            cur = self._db.execute(
                f"SELECT {', '.join(COLUMNS)} FROM hours WHERE period >= ? AND period < ? ORDER BY period",
                (lo, hi),
            )
            return [dict(zip(COLUMNS, r)) for r in cur.fetchall()]

    def csv(self, first_day: str | None = None, last_day: str | None = None) -> str:
        out = io.StringIO()
        w = csv.writer(out, lineterminator="\n")
        w.writerow(COLUMNS)
        for r in self.rows(first_day, last_day):
            w.writerow([r[c] for c in COLUMNS])
        return out.getvalue()

    def close(self) -> None:
        with self._lock:
            self._db.close()
