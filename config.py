"""Edit these defaults in place or override via environment variables."""

from __future__ import annotations

import os

# Vision (local Ollama only)
MODEL = os.environ.get("SCREEN_MONITOR_MODEL", "moondream")
OLLAMA_BASE = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
VISION_MAX_WIDTH = 512

# Timing (seconds)
POLL_INTERVAL_SECONDS = float(os.environ.get("SCREEN_MONITOR_POLL", "2.0"))
RECHECK_INTERVAL_SECONDS = float(os.environ.get("SCREEN_MONITOR_RECHECK", "180"))  # ~3 min
IDLE_THRESHOLD_SECONDS = float(os.environ.get("SCREEN_MONITOR_IDLE", "300"))  # 5 min still mouse
MOUSE_LOG_INTERVAL_SECONDS = float(os.environ.get("SCREEN_MONITOR_MOUSE_LOG", "30"))

# Overlay window (may grow vertically for totals + focus timer)
WINDOW_WIDTH = int(os.environ.get("SCREEN_MONITOR_WIDTH", "248"))
WINDOW_MIN_HEIGHT = int(os.environ.get("SCREEN_MONITOR_HEIGHT", "300"))

# Focus rhythm (gentle; easy to snooze)
WORK_BLOCK_MINUTES = 55
BREAK_BLOCK_MINUTES = 17

# If a title/app rule matches with confidence, skip vision on window change (still recheck on timer)
SKIP_VISION_WHEN_RULE_MATCHES = True

VISION_PROMPT = (
    "What is the user doing on this computer screen? "
    "Reply with one short phrase (under 12 words). No quotes."
)