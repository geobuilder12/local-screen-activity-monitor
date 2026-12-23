"""Local Ollama vision — no network except 127.0.0.1."""

from __future__ import annotations

import base64
import io
import re

import requests
from PIL import Image

from config import MODEL, OLLAMA_BASE, VISION_MAX_WIDTH, VISION_PROMPT

_SECRET_PATTERNS = re.compile(
    r"(password|passwd|api[_\s-]?key|secret|token|credential|otp|2fa)",
    re.IGNORECASE,
)


def redact_label(text: str) -> str:
    cleaned = " ".join(text.split()).strip()
    if not cleaned:
        return "Unknown activity"
    lower = cleaned.lower()
    if _SECRET_PATTERNS.search(lower) and any(
        w in lower for w in ("entering", "typing", "field", "login", "sign")
    ):
        return "Entering credentials (redacted)"
    return cleaned[:200]


def ollama_available() -> tuple[bool, str]:
    try:
        r = requests.get(f"{OLLAMA_BASE}/api/tags", timeout=3)
        r.raise_for_status()
        models = r.json().get("models", [])
        names = {m.get("name", "") for m in models}
        bases = {n.split(":")[0] for n in names}
        want = MODEL.split(":")[0]
        if MODEL in names or want in bases:
            return True, ""
        return False, f"Ollama is running but model '{MODEL}' is not pulled (ollama pull {MODEL})"
    except requests.exceptions.ConnectionError:
        return False, f"Cannot reach Ollama at {OLLAMA_BASE}"
    except requests.RequestException as e:
        return False, f"Ollama check failed: {e}"


def prepare_image(img: Image.Image) -> str:
    w, h = img.size
    if w > VISION_MAX_WIDTH:
        ratio = VISION_MAX_WIDTH / w
        img = img.resize((VISION_MAX_WIDTH, max(1, int(h * ratio))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=75, optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def describe_image(img: Image.Image) -> str:
    b64 = prepare_image(img)
    payload = {
        "model": MODEL,
        "prompt": VISION_PROMPT,
        "images": [b64],
        "stream": False,
        "options": {"temperature": 0.2, "num_predict": 40},
    }
    r = requests.post(f"{OLLAMA_BASE}/api/generate", json=payload, timeout=120)
    r.raise_for_status()
    return redact_label((r.json().get("response") or "").strip())