"""Gentle 55 minute work / 17 minute break rhythm."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from config import BREAK_BLOCK_MINUTES, WORK_BLOCK_MINUTES


@dataclass
class FocusState:
    phase: str  # work | break | off
    ends_at: datetime | None
    snoozed_until: datetime | None


class FocusTimer:
    def __init__(self) -> None:
        self._state = FocusState(phase="off", ends_at=None, snoozed_until=None)

    def start_work_cycle(self) -> None:
        self._state = FocusState(
            phase="work",
            ends_at=datetime.now() + timedelta(minutes=WORK_BLOCK_MINUTES),
            snoozed_until=None,
        )

    def snooze(self, minutes: int = 10) -> None:
        self._state.snoozed_until = datetime.now() + timedelta(minutes=minutes)

    def tick(self) -> FocusState:
        now = datetime.now()
        if self._state.snoozed_until and now < self._state.snoozed_until:
            return self._state
        self._state.snoozed_until = None
        if self._state.phase == "off":
            return self._state
        if self._state.ends_at and now >= self._state.ends_at:
            if self._state.phase == "work":
                self._state.phase = "break"
                self._state.ends_at = now + timedelta(minutes=BREAK_BLOCK_MINUTES)
            else:
                self._state.phase = "work"
                self._state.ends_at = now + timedelta(minutes=WORK_BLOCK_MINUTES)
        return self._state

    def label(self) -> str:
        st = self.tick()
        if st.phase == "off":
            return "Focus: off (tap Start)"
        if st.snoozed_until:
            return f"Snoozed until {st.snoozed_until.strftime('%H:%M')}"
        remaining = ""
        if st.ends_at:
            secs = max(0, int((st.ends_at - datetime.now()).total_seconds()))
            m, s = divmod(secs, 60)
            remaining = f" {m}m{s:02d}s left"
        return f"{'Work' if st.phase == 'work' else 'Break'}:{remaining}"

    @property
    def in_work_block(self) -> bool:
        st = self.tick()
        return st.phase == "work" and not (
            st.snoozed_until and datetime.now() < st.snoozed_until
        )

    def turn_off(self) -> None:
        self._state = FocusState(phase="off", ends_at=None, snoozed_until=None)