#!/usr/bin/env python3
"""VM-friendly checks (no Ollama required for most tests)."""

from __future__ import annotations

import time
from datetime import timedelta
from unittest import mock

from focus_timer import FocusTimer
from project_rules import classify_from_rules, classify_window, should_call_vision_on_change
from time_store import TimeStore, focused_hours_by_project
from tracker import MOUSE_LOG_PATH, TrackerEngine
from weekly_summary import week_start
from window_probe import WindowInfo, get_active_window


def test_weekly_math() -> None:
    test_db = TimeStore().path.parent / "activity_time_test.db"
    if test_db.exists():
        test_db.unlink()
    store = TimeStore(test_db)
    store.open_segment("The Turn", "coding", "cursor", "main.py", "rule", idle=False)
    time.sleep(1.1)
    store.close_open_segments()
    segs = store.segments_in_range(week_start(), week_start() + timedelta(days=7))
    focused = focused_hours_by_project(segs)
    assert "The Turn" in focused and focused["The Turn"] > 0
    test_db.unlink()
    print("weekly_math: ok")


def test_cursor_filename_not_the_turn() -> None:
    clf = classify_from_rules("Cursor", "screen_monitor.py — Grok Build")
    assert clf.project == "Other", clf.project
    assert clf.ambiguous is True
    print("cursor_not_turn: ok")


def test_vision_not_every_poll() -> None:
    calls = [0]
    store = TimeStore()
    engine = TrackerEngine(store, FocusTimer(), vision_counter=calls)
    win = WindowInfo("Firefox", "Yard IQ dashboard")
    clf = classify_window(store, win.app_name, win.title)
    assert clf.project == "Yard IQ"
    assert should_call_vision_on_change(clf, skip_when_matched=True) is False

    def bump(_img):
        calls[0] += 1
        return "editing"

    with mock.patch("tracker.describe_image", side_effect=bump), mock.patch(
        "tracker.ollama_available", return_value=(True, "")
    ):
        engine._handle_window(win, window_changed=True, recheck=False)
        engine._handle_window(win, window_changed=False, recheck=False)
    assert calls[0] == 0
    print("vision_rate: ok")


def test_mouse_log_written() -> None:
    if MOUSE_LOG_PATH.exists():
        MOUSE_LOG_PATH.unlink()
    engine = TrackerEngine(TimeStore(), FocusTimer())
    with mock.patch.object(engine, "_mouse_position", return_value=(10, 20)):
        engine._log_mouse((10, 20), False)
    assert MOUSE_LOG_PATH.exists()
    print("mouse_log: ok")


def test_active_window() -> None:
    print("active_window:", get_active_window())


if __name__ == "__main__":
    test_weekly_math()
    test_cursor_filename_not_the_turn()
    test_vision_not_every_poll()
    test_mouse_log_written()
    test_active_window()