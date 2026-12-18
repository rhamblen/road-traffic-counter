"""The hourly count table (SQLite): one row per hour, three counts.

period is yymmdd-HHMM-HHMM (start and end of the hour), e.g. 261218-1700-1800.
"""

from __future__ import annotations

import csv
import io
import sqlite3
import threading
from datetime import datetime, timedelta

RIGHT = "to_reading_road"        # vehicles moving left-to-right in the picture
LEFT = "to_basingbourne_park"    # vehicles moving right-to-left in the picture
COLUMNS = ["period", RIGHT, LEFT, "total"]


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
