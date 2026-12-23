"""Rule-based project classification + user corrections."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from time_store import TimeStore

RULES_PATH = Path(__file__).resolve().parent / "rules.json"
IDLE_PROJECT = "Idle/Away"


@dataclass
class Classification:
    project: str
    activity: str
    ambiguous: bool
    source: str


def load_rules(path: Path = RULES_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _haystack(app_name: str, title: str) -> str:
    return f"{app_name} {title}".lower()


def classify_from_corrections(store: TimeStore, app_name: str, title: str) -> Classification | None:
    for row in store.list_corrections():
        app_m = (row["match_app"] or "").lower()
        title_m = (row["match_title_substr"] or "").lower()
        if not app_m and not title_m:
            continue
        if app_m and app_m not in app_name.lower():
            continue
        if title_m and title_m not in title.lower():
            continue
        proj = row["project"]
        act = row["activity"] or title[:120] or proj
        return Classification(project=proj, activity=act, ambiguous=False, source="user_correction")
    return None


def classify_from_rules(app_name: str, title: str, rules: dict | None = None) -> Classification:
    rules = rules or load_rules()
    hay = _haystack(app_name, title)
    for entry in rules.get("projects", []):
        name = entry["name"]
        for pat in entry.get("patterns", []):
            if pat.lower() in hay:
                activity = title[:120] or name
                return Classification(
                    project=name,
                    activity=activity,
                    ambiguous=False,
                    source="rule",
                )
    default = rules.get("default_project", "Other")
    return Classification(
        project=default,
        activity=title[:120] or default,
        ambiguous=bool(rules.get("ambiguous_default", True)),
        source="rule",
    )


def classify_window(store: TimeStore, app_name: str, title: str) -> Classification:
    corr = classify_from_corrections(store, app_name, title)
    if corr:
        return corr
    return classify_from_rules(app_name, title)


def refine_with_vision_label(rules: dict, project: str, vision_text: str) -> str:
    v = vision_text.lower()
    for kw in rules.get("leisure_from_vision", []):
        if kw.lower() in v:
            return "Leisure"
    return project


def should_call_vision_on_change(clf: Classification, skip_when_matched: bool) -> bool:
    """Window change: vision unless a confident rule/correction matched and skipping is enabled."""
    if skip_when_matched and not clf.ambiguous and clf.project not in ("Other",):
        return False
    return True