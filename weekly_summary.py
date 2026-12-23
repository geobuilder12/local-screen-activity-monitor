"""Weekly totals, attention patterns, and counting methodology."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timedelta

from project_rules import IDLE_PROJECT
from time_store import Segment, TimeStore, focused_hours_by_project, project_durations

METHODOLOGY = """
How weekly hours are counted (local, honest):
- **Project hours** come from **focused foreground-window segments**, not from editor or browser names alone.
- A vague title (e.g. `screen_monitor.py — Cursor`) stays **Other** unless **rules.json** names the project
  (e.g. "the turn" in the title) or you set a **Correct** title-specific rule.
- **Idle/Away** segments are excluded from project totals.
- Vision and corrections refine **activity** text; they do not silently assign The Turn without a project signal.
"""

_DELEGABLE_HINTS = re.compile(
    r"(email|inbox|calendar|schedul|meeting prep|copying|paste|data entry|"
    r"spreadsheet|invoice|filing|organizing files|rename|bulk|repetitive|"
    r"status update|timesheet|expense report|password reset|form fill)",
    re.IGNORECASE,
)


def week_start(dt: datetime | None = None) -> datetime:
    dt = dt or datetime.now()
    monday = dt - timedelta(days=dt.weekday())
    return monday.replace(hour=0, minute=0, second=0, microsecond=0)


def week_range(dt: datetime | None = None) -> tuple[datetime, datetime]:
    start = week_start(dt)
    return start, start + timedelta(days=7)


def _segment_seconds(seg: Segment, now: datetime) -> float:
    start = datetime.fromisoformat(seg.start_ts)
    end = datetime.fromisoformat(seg.end_ts) if seg.end_ts else now
    return max(0.0, (end - start).total_seconds())


def _rollup(segments: list[Segment], key_fn) -> list[tuple[str, float]]:
    now = datetime.now()
    totals: dict[str, float] = defaultdict(float)
    for seg in segments:
        if seg.idle or seg.project == IDLE_PROJECT:
            continue
        k = key_fn(seg)
        if not k:
            continue
        totals[k] += _segment_seconds(seg, now)
    return sorted(totals.items(), key=lambda x: x[1], reverse=True)


def delegable_candidates(
    segments: list[Segment], min_occurrences: int = 2, min_minutes: float = 20.0
) -> list[tuple[str, float, int]]:
    """Repeated activities that match delegable heuristics (local keyword list)."""
    now = datetime.now()
    by_activity: dict[str, tuple[float, int]] = {}
    for seg in segments:
        if seg.idle or seg.project == IDLE_PROJECT:
            continue
        act = (seg.activity or "").strip()
        if len(act) < 8:
            continue
        if not _DELEGABLE_HINTS.search(act):
            continue
        secs = _segment_seconds(seg, now)
        prev = by_activity.get(act, (0.0, 0))
        by_activity[act] = (prev[0] + secs, prev[1] + 1)
    out = [
        (act, secs, n)
        for act, (secs, n) in by_activity.items()
        if n >= min_occurrences and secs >= min_minutes * 60
    ]
    out.sort(key=lambda x: x[1], reverse=True)
    return out


def weekly_report(store: TimeStore | None = None) -> str:
    store = store or TimeStore()
    start, end = week_range()
    segments = store.segments_in_range(start, end)
    focused = focused_hours_by_project(segments, idle_project=IDLE_PROJECT)
    all_totals = project_durations(segments)
    idle_secs = all_totals.get(IDLE_PROJECT, 0.0)

    lines = [
        f"Week of {start.date().isoformat()} (local)",
        "",
        "Focused hours by project (idle excluded):",
    ]
    for proj, secs in sorted(focused.items(), key=lambda x: x[1], reverse=True):
        lines.append(f"  {proj}: {secs / 3600:.2f} h")
    lines.append(f"  Idle/Away (not in project totals): {idle_secs / 3600:.2f} h")
    lines.extend(["", *weekly_attention_section(segments)])
    return "\n".join(lines)


def weekly_attention_section(segments: list[Segment]) -> list[str]:
    titles = _rollup(segments, lambda s: (s.window_title or "").strip()[:120])[:8]
    activities = _rollup(segments, lambda s: (s.activity or "").strip()[:120])[:8]
    delegable = delegable_candidates(segments)[:5]

    lines = [
        "— Where attention went —",
        "Top window titles (focused time):",
    ]
    if titles:
        for title, secs in titles:
            lines.append(f"  {secs / 3600:.2f} h — {title}")
    else:
        lines.append("  (no segments this week)")

    lines.append("")
    lines.append("Top activities (focused time):")
    if activities:
        for act, secs in activities:
            lines.append(f"  {secs / 3600:.2f} h — {act}")
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append("Possibly delegable (repeated + keyword heuristic):")
    if delegable:
        for act, secs, n in delegable:
            lines.append(f"  {secs / 3600:.2f} h ×{n} — {act}")
    else:
        lines.append("  (none flagged — add more history or use Correct labels)")
    return lines


def format_today_totals(store: TimeStore) -> str:
    t = store.today_totals()
    if not t:
        return "Today: (no data yet)"
    parts = []
    for proj, secs in sorted(t.items(), key=lambda x: x[1], reverse=True):
        if proj == IDLE_PROJECT:
            continue
        parts.append(f"{proj} {secs / 3600:.1f}h")
    idle = t.get(IDLE_PROJECT, 0)
    if idle:
        parts.append(f"idle {idle / 3600:.1f}h")
    return "Today: " + ", ".join(parts[:5])