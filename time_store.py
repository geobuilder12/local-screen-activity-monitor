"""SQLite storage for time ranges and user corrections."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
DB_PATH = SCRIPT_DIR / "activity_time.db"


@dataclass
class Segment:
    id: int
    start_ts: str
    end_ts: str | None
    project: str
    activity: str
    app_name: str
    window_title: str
    source: str
    idle: int

    @property
    def duration_seconds(self) -> float:
        start = datetime.fromisoformat(self.start_ts)
        end = (
            datetime.fromisoformat(self.end_ts)
            if self.end_ts
            else datetime.now()
        )
        return max(0.0, (end - start).total_seconds())


class TimeStore:
    def __init__(self, path: Path = DB_PATH) -> None:
        self.path = path
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._conn() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS segments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    start_ts TEXT NOT NULL,
                    end_ts TEXT,
                    project TEXT NOT NULL,
                    activity TEXT NOT NULL,
                    app_name TEXT,
                    window_title TEXT,
                    source TEXT NOT NULL,
                    idle INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS corrections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_app TEXT,
                    match_title_substr TEXT,
                    project TEXT NOT NULL,
                    activity TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_segments_start ON segments(start_ts);
                CREATE INDEX IF NOT EXISTS idx_segments_project ON segments(project);
                """
            )

    def open_segment(
        self,
        project: str,
        activity: str,
        app_name: str,
        window_title: str,
        source: str,
        idle: bool = False,
    ) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            cur = c.execute(
                """
                INSERT INTO segments (start_ts, end_ts, project, activity, app_name, window_title, source, idle)
                VALUES (?, NULL, ?, ?, ?, ?, ?, ?)
                """,
                (now, project, activity, app_name, window_title, source, int(idle)),
            )
            return int(cur.lastrowid)

    def close_segment(self, seg_id: int, end: datetime | None = None) -> None:
        ts = (end or datetime.now()).isoformat(timespec="seconds")
        with self._conn() as c:
            c.execute("UPDATE segments SET end_ts = ? WHERE id = ?", (ts, seg_id))

    def close_open_segments(self) -> None:
        ts = datetime.now().isoformat(timespec="seconds")
        with self._conn() as c:
            c.execute(
                "UPDATE segments SET end_ts = ? WHERE end_ts IS NULL",
                (ts,),
            )

    def update_segment(
        self, seg_id: int, project: str | None = None, activity: str | None = None, source: str | None = None
    ) -> None:
        parts: list[str] = []
        vals: list[Any] = []
        if project is not None:
            parts.append("project = ?")
            vals.append(project)
        if activity is not None:
            parts.append("activity = ?")
            vals.append(activity)
        if source is not None:
            parts.append("source = ?")
            vals.append(source)
        if not parts:
            return
        vals.append(seg_id)
        with self._conn() as c:
            c.execute(f"UPDATE segments SET {', '.join(parts)} WHERE id = ?", vals)

    def get_segment(self, seg_id: int) -> Segment | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM segments WHERE id = ?", (seg_id,)).fetchone()
        return _row_segment(row) if row else None

    def add_correction(
        self, project: str, activity: str | None, app_name: str, title_substr: str
    ) -> None:
        with self._conn() as c:
            c.execute(
                """
                INSERT INTO corrections (match_app, match_title_substr, project, activity)
                VALUES (?, ?, ?, ?)
                """,
                (app_name or "", title_substr or "", project, activity),
            )

    def list_corrections(self) -> list[sqlite3.Row]:
        with self._conn() as c:
            return list(c.execute("SELECT * FROM corrections ORDER BY id DESC"))

    def segments_in_range(self, start: datetime, end: datetime) -> list[Segment]:
        with self._conn() as c:
            rows = c.execute(
                """
                SELECT * FROM segments
                WHERE start_ts < ? AND (end_ts IS NULL OR end_ts > ?)
                """,
                (end.isoformat(timespec="seconds"), start.isoformat(timespec="seconds")),
            ).fetchall()
        return [_row_segment(r) for r in rows]

    def today_totals(self) -> dict[str, float]:
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow = today + timedelta(days=1)
        return project_durations(self.segments_in_range(today, tomorrow))


def _row_segment(row: sqlite3.Row) -> Segment:
    return Segment(
        id=row["id"],
        start_ts=row["start_ts"],
        end_ts=row["end_ts"],
        project=row["project"],
        activity=row["activity"],
        app_name=row["app_name"] or "",
        window_title=row["window_title"] or "",
        source=row["source"],
        idle=int(row["idle"]),
    )


def project_durations(segments: list[Segment]) -> dict[str, float]:
    totals: dict[str, float] = {}
    now = datetime.now()
    for s in segments:
        start = datetime.fromisoformat(s.start_ts)
        end = datetime.fromisoformat(s.end_ts) if s.end_ts else now
        secs = max(0.0, (end - start).total_seconds())
        totals[s.project] = totals.get(s.project, 0.0) + secs
    return totals


def focused_hours_by_project(
    segments: list[Segment], idle_project: str = "Idle/Away"
) -> dict[str, float]:
    """Focused time = non-idle segment durations (idle is tracked separately)."""
    totals: dict[str, float] = {}
    now = datetime.now()
    for s in segments:
        if s.idle or s.project == idle_project:
            continue
        start = datetime.fromisoformat(s.start_ts)
        end = datetime.fromisoformat(s.end_ts) if s.end_ts else now
        secs = max(0.0, (end - start).total_seconds())
        totals[s.project] = totals.get(s.project, 0.0) + secs
    return totals