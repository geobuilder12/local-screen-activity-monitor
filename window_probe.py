"""Active window detection — local OS APIs only."""

from __future__ import annotations

import os
import platform
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class WindowInfo:
    app_name: str
    title: str

    def key(self) -> tuple[str, str]:
        return (self.app_name or "", self.title or "")


def get_active_window() -> WindowInfo | None:
    system = platform.system()
    if system == "Linux":
        return _linux_active_window()
    if system == "Windows":
        return _windows_active_window()
    if system == "Darwin":
        return _macos_active_window()
    return None


def _linux_active_window() -> WindowInfo | None:
    if not (os_display_ready()):
        return None
    try:
        wid = subprocess.check_output(
            ["xdotool", "getactivewindow"], stderr=subprocess.DEVNULL, text=True
        ).strip()
        if not wid or wid == "0":
            return None
        title = subprocess.check_output(
            ["xdotool", "getwindowname", wid], stderr=subprocess.DEVNULL, text=True
        ).strip()
        wm = subprocess.check_output(
            ["xprop", "-id", wid, "WM_CLASS"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        app = _parse_wm_class(wm) or "unknown"
        return WindowInfo(app_name=app, title=title or "")
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return _linux_xprop_fallback()


def _parse_wm_class(wm_line: str) -> str:
    import re

    # WM_CLASS(STRING) = "instance", "Class"
    parts = re.findall(r'"([^"]*)"', wm_line)
    return (parts[-1] if parts else "").strip() or (parts[0] if parts else "")


def _linux_xprop_fallback() -> WindowInfo | None:
    try:
        out = subprocess.check_output(
            ["xprop", "-root", "_NET_ACTIVE_WINDOW"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        wid = out.split()[-1]
        if wid in ("0x0", "0"):
            return None
        title = subprocess.check_output(
            ["xprop", "-id", wid, "WM_NAME"],
            stderr=subprocess.DEVNULL,
            text=True,
        )
        if "=" in title:
            title = title.split("=", 1)[1].strip().strip('"')
        else:
            title = ""
        wm = subprocess.check_output(
            ["xprop", "-id", wid, "WM_CLASS"],
            stderr=subprocess.DEVNULL,
            text=True,
        )
        app = _parse_wm_class(wm) or "unknown"
        return WindowInfo(app_name=app, title=title)
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return None


def _windows_active_window() -> WindowInfo | None:
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        length = user32.GetWindowTextLengthW(hwnd) + 1
        buf = ctypes.create_unicode_buffer(length)
        user32.GetWindowTextW(hwnd, buf, length)
        title = buf.value or ""
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        app = _windows_process_name(kernel32, pid.value) or "unknown"
        return WindowInfo(app_name=app, title=title)
    except Exception:
        return None


def _windows_process_name(kernel32, pid: int) -> str:
    import ctypes as ct

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf = ct.create_unicode_buffer(260)
        size = ct.c_uint(260)
        if hasattr(kernel32, "QueryFullProcessImageNameW"):
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ct.byref(size)):
                return buf.value.rsplit("\\", 1)[-1].replace(".exe", "")
    finally:
        kernel32.CloseHandle(handle)
    return ""


def _macos_active_window() -> WindowInfo | None:
    script = """
    tell application "System Events"
      set frontApp to name of first application process whose frontmost is true
      set windowTitle to ""
      try
        tell process frontApp
          if (count of windows) > 0 then
            set windowTitle to name of front window
          end if
        end tell
      end tell
      return frontApp & "||" & windowTitle
    end tell
    """
    try:
        out = subprocess.check_output(
            ["osascript", "-e", script], stderr=subprocess.DEVNULL, text=True
        ).strip()
        if "||" in out:
            app, title = out.split("||", 1)
            return WindowInfo(app_name=app.strip(), title=title.strip())
        return WindowInfo(app_name=out, title="")
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return None


def os_display_ready() -> bool:
    if platform.system() != "Linux":
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))

