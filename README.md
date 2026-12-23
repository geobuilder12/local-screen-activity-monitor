# Local screen activity & time tracker

Tracks **how you spend time** on your own machine: active window (app + title), sparse **Ollama** vision labels, mouse idle detection, project rules, weekly totals, and a gentle **55m work / 17m break** nudge. **No cloud APIs** — screenshots and logs never leave the box except `http://127.0.0.1:11434` for Ollama.

Compared to the older pixel-diff monitor, this version calls the vision model **on window change** (and on a **3-minute recheck** while the same window stays focused), not every few seconds.

## Hardware (AMD Radeon RX 9060–class)

- **Default model:** `moondream` (edit `config.py` or `SCREEN_MONITOR_MODEL`)
- Optional: `llava:7b`, `qwen2.5vl:7b` — pull with `ollama pull …`

## Install

1. Install [Ollama](https://ollama.com) and run `ollama pull moondream`.
2. Python 3.10+.

**Linux (X11):** `xdotool` and `xprop` for active window titles (apt: `xdotool x11-utils`).  
**macOS:** grant **Accessibility** + **Screen Recording** to Terminal/your Python app; uses `osascript`.  
**Windows:** uses Win32 foreground window APIs.

```bash
cd screen-monitor
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python screen_monitor.py
```

## Configuration (`config.py`)

| Setting | Default | Purpose |
|---------|---------|---------|
| `POLL_INTERVAL_SECONDS` | `2` | How often to read foreground window + mouse |
| `RECHECK_INTERVAL_SECONDS` | `180` (~3 min) | Re-run vision on the **same** window |
| `IDLE_THRESHOLD_SECONDS` | `300` (5 min) | Mouse still → **Idle/Away** segment |
| `MOUSE_LOG_INTERVAL_SECONDS` | `30` | Append `mouse_log.jsonl` |
| `SKIP_VISION_WHEN_RULE_MATCHES` | `True` | Skip vision on window change if `rules.json` matched |
| `WINDOW_WIDTH` / `WINDOW_MIN_HEIGHT` | `248` × `300` | Always-on-top overlay |

Edit **`rules.json`** to map **project names in titles** (e.g. `the turn`, `yard iq`) — not editor names like Cursor. Use **Correct** in the UI to save title-specific rules when a filename alone is ambiguous.

## UI (always on top)

- Current **project**, **activity**, window line  
- **Today** project totals  
- **Focus** timer (55/17) — **Focus** toggles cycle, **Snooze** 10 minutes  
- **Correct** — fix project/activity; saved for future matching windows  
- **Week** — focused hours, top titles/activities, and locally flagged repetitive work (see `WEEKLY_SUMMARY.md`)  
- **Pause** / **Resume** / **Quit**

Leisure during a work block → short on-screen nudge; optional **local** speech via `espeak` / `say` / Windows SAPI (no network).

## Local files (created at runtime)

| File | Contents |
|------|-----------|
| `activity_time.db` | Time **ranges** (start, end, project, activity, window) |
| `focus_events.log` | Window changes & vision calls (text only) |
| `mouse_log.jsonl` | Periodic mouse samples + idle flag |

## Weekly summary

See **`WEEKLY_SUMMARY.md`** for the counting method (focused window segments excluding Idle/Away).

## Platform limits

| OS | Notes |
|----|--------|
| **Linux X11** | Best support (`xdotool`) |
| **Linux Wayland** | Active window, capture, and always-on-top may fail or be incomplete |
| **macOS** | Permissions required; speech via `say` |
| **Windows** | `HWND_TOPMOST` + foreground HWND |

## Modules

- `screen_monitor.py` — entry + Tk UI  
- `tracker.py` — polling loop  
- `window_probe.py` — OS foreground window  
- `time_store.py` — SQLite segments  
- `project_rules.py` + `rules.json` — classification  
- `vision_client.py` — Ollama  
- `focus_timer.py`, `weekly_summary.py`, `config.py`

## Zip layout

`screen_monitor.zip` contains this folder’s source and docs for offline copy.