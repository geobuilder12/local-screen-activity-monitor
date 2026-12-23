#!/usr/bin/env python3
"""
Local screen activity & time tracker.

Window focus + sparse Ollama vision labels; mouse idle detection; weekly totals.
All data stays on this machine (127.0.0.1 for Ollama only).
"""

from __future__ import annotations

import ctypes
import os
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox, simpledialog

import config
from focus_timer import FocusTimer
from time_store import TimeStore
from tracker import TrackerEngine
from weekly_summary import format_today_totals, weekly_report


def apply_always_on_top(root: tk.Tk) -> None:
    root.attributes("-topmost", True)
    if sys.platform == "win32":
        try:
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id())  # type: ignore[attr-defined]
            HWND_TOPMOST = -1
            SWP_NOMOVE, SWP_NOSIZE, SWP_SHOWWINDOW = 0x0002, 0x0001, 0x0040
            ctypes.windll.user32.SetWindowPos(  # type: ignore[attr-defined]
                hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
            )
        except Exception:
            pass


class ActivityApp:
    def __init__(self) -> None:
        self.store = TimeStore()
        self.focus = FocusTimer()
        self.root = tk.Tk()
        self.root.title("Activity")
        self.root.geometry(
            f"{config.WINDOW_WIDTH}x{config.WINDOW_MIN_HEIGHT}+60+60"
        )
        self.root.minsize(config.WINDOW_WIDTH, config.WINDOW_MIN_HEIGHT)
        self.root.resizable(False, True)
        self.root.configure(bg="#1e1e1e")
        apply_always_on_top(self.root)
        self.root.protocol("WM_DELETE_WINDOW", self.quit_app)

        small = tkfont.Font(size=7)
        self._status = tk.StringVar(value="Starting…")
        self._project = tk.StringVar(value="—")
        self._activity = tk.StringVar(value="—")
        self._today = tk.StringVar(value="Today: …")
        self._focus = tk.StringVar(value=self.focus.label())
        self._nudge = tk.StringVar(value="")

        hdr = tk.Label(
            self.root,
            textvariable=self._status,
            bg="#2a2a2a",
            fg="#ccc",
            font=small,
            wraplength=config.WINDOW_WIDTH - 8,
            justify=tk.LEFT,
            padx=4,
            pady=2,
        )
        hdr.pack(side=tk.TOP, fill=tk.X)

        for label, var in (("Project", self._project), ("Activity", self._activity)):
            tk.Label(
                self.root,
                text=f"{label}:",
                bg="#1e1e1e",
                fg="#888",
                font=small,
                anchor="w",
            ).pack(fill=tk.X, padx=4)
            tk.Label(
                self.root,
                textvariable=var,
                bg="#1e1e1e",
                fg="#e8e8e8",
                font=small,
                wraplength=config.WINDOW_WIDTH - 10,
                justify=tk.LEFT,
                anchor="w",
            ).pack(fill=tk.X, padx=6)

        tk.Label(
            self.root,
            textvariable=self._today,
            bg="#252525",
            fg="#9cf",
            font=small,
            wraplength=config.WINDOW_WIDTH - 8,
            justify=tk.LEFT,
            padx=4,
            pady=3,
        ).pack(fill=tk.X)

        tk.Label(
            self.root,
            textvariable=self._focus,
            bg="#1e1e1e",
            fg="#fc9",
            font=small,
            padx=4,
        ).pack(fill=tk.X)

        tk.Label(
            self.root,
            textvariable=self._nudge,
            bg="#3a2020",
            fg="#faa",
            font=small,
            wraplength=config.WINDOW_WIDTH - 8,
            padx=4,
            pady=2,
        ).pack(fill=tk.X)

        btn_outer = tk.Frame(self.root, bg="#1e1e1e")
        btn_outer.pack(side=tk.BOTTOM, fill=tk.X, padx=2, pady=2)

        rows = (
            (("Pause", self.pause), ("Resume", self.resume)),
            (("Correct", self.correct_label), ("Week", self.show_week)),
            (("Focus", self.toggle_focus), ("Snooze", self.snooze_focus)),
            (("Quit", self.quit_app),),
        )
        for labels in rows:
            row = tk.Frame(btn_outer, bg="#1e1e1e")
            row.pack(fill=tk.X, pady=1)
            for i, (text, cmd) in enumerate(labels):
                tk.Button(row, text=text, command=cmd, font=small).grid(
                    row=0, column=i, sticky="ew", padx=1
                )
                row.grid_columnconfigure(i, weight=1, uniform="b")

        self.tracker = TrackerEngine(self.store, self.focus, on_update=self._on_tracker)
        self.tracker.start()
        self.root.after(1000, self._tick_ui)
        self.root.after(500, self._refresh_topmost)

    def _refresh_topmost(self) -> None:
        apply_always_on_top(self.root)
        self.root.after(2000, self._refresh_topmost)

    def _on_tracker(self, data: dict) -> None:
        def apply() -> None:
            if data.get("clear_display"):
                self._project.set("—")
                self._activity.set("—")
                if "status" in data:
                    self._status.set(data["status"])
                return
            if "status" in data:
                self._status.set(data["status"])
            if "project" in data:
                self._project.set(data["project"])
            if "activity" in data:
                self._activity.set(data["activity"])
            if data.get("app") is not None or data.get("title") is not None:
                self._status.set(
                    f"{data.get('app', '')} — {data.get('title', '')[:50]}"
                )
            if "nudge" in data:
                self._nudge.set(data["nudge"])
            if data.get("today"):
                self._today.set(format_today_totals(self.store))

        self.root.after(0, apply)

    def _tick_ui(self) -> None:
        self._focus.set(self.focus.label())
        self.root.after(1000, self._tick_ui)

    def pause(self) -> None:
        self.tracker.set_paused(True)
        self._status.set("Paused")

    def resume(self) -> None:
        self.tracker.set_paused(False)
        self._status.set("Resumed")

    def correct_label(self) -> None:
        project = simpledialog.askstring(
            "Correct project",
            "Project name (e.g. The Turn, Yard IQ, Leisure):",
            parent=self.root,
        )
        if not project:
            return
        activity = simpledialog.askstring(
            "Activity",
            "Short activity label (optional):",
            parent=self.root,
        )
        win = self.tracker.last_win
        app = win.app_name if win else ""
        title = win.title if win else ""
        self.store.add_correction(project, activity, app, title[:80])
        if self.tracker._seg_id:
            self.store.update_segment(
                self.tracker._seg_id,
                project=project,
                activity=activity or project,
                source="user_correction",
            )
            self._project.set(project)
            if activity:
                self._activity.set(activity)
        messagebox.showinfo(
            "Saved",
            "Correction saved — future matching windows use this project.",
            parent=self.root,
        )

    def show_week(self) -> None:
        messagebox.showinfo("Weekly summary", weekly_report(self.store), parent=self.root)

    def toggle_focus(self) -> None:
        if self.focus._state.phase == "off":
            self.focus.start_work_cycle()
        else:
            self.focus.turn_off()
        self._focus.set(self.focus.label())

    def snooze_focus(self) -> None:
        self.focus.snooze(10)
        self._nudge.set("")
        self._focus.set(self.focus.label())

    def quit_app(self) -> None:
        self.tracker.stop()
        self.store.close_open_segments()
        self.root.quit()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main() -> int:
    if sys.platform == "linux" and os.environ.get("WAYLAND_DISPLAY") and not os.environ.get(
        "DISPLAY"
    ):
        print(
            "Wayland may limit window titles, capture, and always-on-top. See README.",
            file=sys.stderr,
        )
    ActivityApp().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())