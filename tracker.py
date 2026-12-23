"""Background polling: window focus, idle mouse, sparse vision calls."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from mss import mss
from PIL import Image

import config
from focus_timer import FocusTimer
from project_rules import (
    IDLE_PROJECT,
    Classification,
    classify_window,
    load_rules,
    refine_with_vision_label,
    should_call_vision_on_change,
)
from time_store import TimeStore
from vision_client import describe_image, ollama_available
from window_probe import WindowInfo, get_active_window

MOUSE_LOG_PATH = Path(__file__).resolve().parent / "mouse_log.jsonl"
EVENT_LOG_PATH = Path(__file__).resolve().parent / "focus_events.log"


class TrackerEngine:
    def __init__(
        self,
        store: TimeStore,
        focus: FocusTimer,
        on_update: Callable[[dict], None] | None = None,
        vision_counter: list[int] | None = None,
    ) -> None:
        self.store = store
        self.focus = focus
        self.on_update = on_update or (lambda _x: None)
        self._vision_calls = vision_counter if vision_counter is not None else [0]
        self._stop = threading.Event()
        self._paused = False
        self._thread: threading.Thread | None = None
        self._rules = load_rules()

        self._seg_id: int | None = None
        self._window_key: tuple[str, str] | None = None
        self._last_vision_at: float = 0.0
        self._last_mouse: tuple[int, int] | None = None
        self._last_mouse_move: float = time.monotonic()
        self._last_mouse_log: float = 0.0
        self._nudge_shown_at: float = 0.0
        self.last_win: WindowInfo | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._seg_id is not None:
            self.store.close_segment(self._seg_id)
            self._seg_id = None

    def set_paused(self, paused: bool) -> None:
        self._paused = paused

    def _emit(self, payload: dict) -> None:
        self.on_update(payload)

    def _mouse_position(self) -> tuple[int, int] | None:
        try:
            from pynput.mouse import Controller

            pos = Controller().position
            return int(pos[0]), int(pos[1])
        except Exception:
            if _linux_mouse():
                return _linux_mouse()
        return None

    def _log_mouse(self, pos: tuple[int, int], idle: bool) -> None:
        now = time.time()
        if now - self._last_mouse_log < config.MOUSE_LOG_INTERVAL_SECONDS:
            return
        self._last_mouse_log = now
        entry = {
            "ts": datetime.now().isoformat(timespec="seconds"),
            "x": pos[0],
            "y": pos[1],
            "idle": idle,
        }
        with open(MOUSE_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def _is_idle(self) -> bool:
        return (time.monotonic() - self._last_mouse_move) >= config.IDLE_THRESHOLD_SECONDS

    def _capture(self) -> Image.Image:
        with mss() as sct:
            mon = sct.monitors[1]
            shot = sct.grab(mon)
            return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    def _vision(self, img: Image.Image, reason: str) -> str | None:
        ok, msg = ollama_available()
        if not ok:
            self._emit({"status": msg})
            return None
        try:
            label = describe_image(img)
            self._vision_calls[0] += 1
            self._last_vision_at = time.monotonic()
            _append_event(f"vision({reason}): {label[:80]}")
            return label
        except Exception as e:
            self._emit({"status": f"Vision error: {e}"})
            return None

    def _begin_segment(
        self,
        clf: Classification,
        win: WindowInfo | None,
        idle: bool = False,
    ) -> None:
        if self._seg_id is not None:
            self.store.close_segment(self._seg_id)
        app = win.app_name if win else ""
        title = win.title if win else ""
        project = IDLE_PROJECT if idle else clf.project
        activity = "Away from desk" if idle else clf.activity
        source = "idle" if idle else clf.source
        self._seg_id = self.store.open_segment(
            project=project,
            activity=activity,
            app_name=app,
            window_title=title,
            source=source,
            idle=idle,
        )
        _append_event(
            f"segment start project={project} app={app!r} title={title[:60]!r}"
        )

    def _handle_window(
        self, win: WindowInfo, *, window_changed: bool, recheck: bool
    ) -> None:
        self.last_win = win
        clf = classify_window(self.store, win.app_name, win.title)
        activity = clf.activity
        project = clf.project
        need_vision = False
        if window_changed:
            need_vision = should_call_vision_on_change(
                clf, config.SKIP_VISION_WHEN_RULE_MATCHES
            )
        elif recheck:
            need_vision = True

        if need_vision:
            img = self._capture()
            vision = self._vision(img, "change" if window_changed else "recheck")
            if vision:
                activity = vision
                project = refine_with_vision_label(self._rules, project, vision)
                clf = Classification(
                    project=project,
                    activity=activity,
                    ambiguous=False,
                    source="vision",
                )
        elif window_changed or recheck:
            self._last_vision_at = time.monotonic()

        if self._seg_id is None or window_changed:
            self._begin_segment(clf, win, idle=False)
        else:
            self.store.update_segment(
                self._seg_id, project=project, activity=activity, source=clf.source
            )

        self._maybe_nudge_leisure(project)
        self._emit(
            {
                "project": project,
                "activity": activity,
                "app": win.app_name,
                "title": win.title,
                "vision_calls": self._vision_calls[0],
            }
        )

    def _maybe_nudge_leisure(self, project: str) -> None:
        if project != "Leisure" or not self.focus.in_work_block:
            return
        now = time.monotonic()
        if now - self._nudge_shown_at < 120:
            return
        self._nudge_shown_at = now
        msg = "Gentle nudge: leisure app during work block — snooze or refocus when ready."
        self._emit({"nudge": msg})
        _local_speech("Consider switching back to your work block.")

    def _loop(self) -> None:
        while not self._stop.is_set():
            if self._paused:
                time.sleep(0.5)
                continue

            pos = self._mouse_position()
            if pos:
                if self._last_mouse is None or pos != self._last_mouse:
                    self._last_mouse = pos
                    self._last_mouse_move = time.monotonic()
                self._log_mouse(pos, self._is_idle())

            if self._is_idle():
                if self._seg_id is None or not _seg_is_idle(self.store, self._seg_id):
                    self._begin_segment(
                        Classification(IDLE_PROJECT, "Away", False, "idle"),
                        None,
                        idle=True,
                    )
                self._emit({"project": IDLE_PROJECT, "activity": "Away", "idle": True})
                time.sleep(config.POLL_INTERVAL_SECONDS)
                continue

            win = get_active_window()
            if win is None:
                if self._seg_id is not None and not _seg_is_idle(self.store, self._seg_id):
                    self.store.close_segment(self._seg_id)
                    self._seg_id = None
                self._window_key = None
                self.last_win = None
                self._emit(
                    {
                        "status": "No active window (display/Wayland?)",
                        "clear_display": True,
                    }
                )
                time.sleep(config.POLL_INTERVAL_SECONDS)
                continue

            key = win.key()
            window_changed = self._window_key is not None and key != self._window_key
            leaving_idle = self._seg_id is not None and _seg_is_idle(self.store, self._seg_id)
            if self._window_key is None or leaving_idle:
                window_changed = True

            since_vision = time.monotonic() - self._last_vision_at
            recheck = (
                not window_changed
                and self._window_key is not None
                and since_vision >= config.RECHECK_INTERVAL_SECONDS
            )

            if window_changed and self._window_key is not None and key != self._window_key:
                _append_event(f"window change -> {win.app_name} | {win.title[:80]}")
            elif self._window_key is None:
                _append_event(f"initial window -> {win.app_name} | {win.title[:80]}")

            self._window_key = key

            if window_changed or recheck or self._seg_id is None:
                self._handle_window(win, window_changed=window_changed, recheck=recheck)

            self._emit({"today": True})
            time.sleep(config.POLL_INTERVAL_SECONDS)


def _seg_is_idle(store: TimeStore, seg_id: int) -> bool:
    seg = store.get_segment(seg_id)
    return bool(seg and seg.idle)


def _append_event(line: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(EVENT_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(f"{ts} - {line}\n")


def _linux_mouse() -> tuple[int, int] | None:
    try:
        out = subprocess.check_output(
            ["xdotool", "getmouselocation", "--shell"],
            stderr=subprocess.DEVNULL,
            text=True,
        )
        x = y = None
        for line in out.splitlines():
            if line.startswith("X="):
                x = int(line.split("=")[1])
            if line.startswith("Y="):
                y = int(line.split("=")[1])
        if x is not None and y is not None:
            return x, y
    except Exception:
        return None
    return None


def _local_speech(text: str) -> None:
    import platform
    import shutil

    try:
        if platform.system() == "Darwin" and shutil.which("say"):
            subprocess.Popen(["say", text[:120]], stderr=subprocess.DEVNULL)
        elif shutil.which("espeak"):
            subprocess.Popen(["espeak", text[:120]], stderr=subprocess.DEVNULL)
        elif platform.system() == "Windows":
            subprocess.Popen(
                [
                    "powershell",
                    "-Command",
                    f"Add-Type -AssemblyName System.Speech;"
                    f"$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                    f"$s.Speak('{text[:80].replace(chr(39), '')}')",
                ],
                stderr=subprocess.DEVNULL,
            )
    except Exception:
        pass