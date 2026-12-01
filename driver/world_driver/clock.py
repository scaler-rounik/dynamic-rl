"""The world's virtual clock, anchored to the clone's own "now".

- frozen clones: the clone's now is the anchor, forever. Time passes only in the world: "time by data"
  (an expired row's stored end is moved to the clone's now minus one second).
- running clones: the clone's now = anchor + real time since its clock started (its clock-start file),
  or real time when there is no anchor.
- The virtual clock starts at the clone's now and runs at `speed` virtual seconds per real second.
  In episode mode it is driven by the engine (no wall time at all), so a run replays exactly.
"""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path
from typing import Any

from .registry import ROOT, CloneEntry

UTC = dt.timezone.utc


def parse_anchor(anchor: str | None) -> dt.datetime | None:
    if not anchor:
        return None
    text = anchor.strip().replace("Z", "+00:00")
    when = dt.datetime.fromisoformat(text)
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def _clock_start(entry: CloneEntry | None) -> float | None:
    """The clone's clock-start (epoch seconds), from its sandbox clock file, if it has one."""
    if entry is None:
        return None
    path = ROOT / ".sandboxes" / entry.name / ".clock-started-at"
    try:
        return float(Path(path).read_text().strip())
    except (OSError, ValueError):
        return None


def clone_now(clock: dict[str, Any], entry: CloneEntry | None = None, wall: float | None = None) -> dt.datetime:
    """What the clone itself believes "now" is."""
    wall = time.time() if wall is None else wall
    anchor = parse_anchor(clock.get("anchor"))
    mode = clock.get("mode", "real")
    if mode == "frozen" and anchor:
        return anchor
    if mode == "running" and anchor:
        start = _clock_start(entry)
        return anchor + dt.timedelta(seconds=wall - start) if start else anchor
    return dt.datetime.fromtimestamp(wall, UTC)


class VirtualClock:
    """Virtual time = start + speed * elapsed. `manual=True` (episodes) never reads wall time: the engine
    advances it explicitly, tick by tick."""

    def __init__(self, start: dt.datetime, speed: float = 1.0, manual: bool = False):
        self.start = start
        self.speed = speed
        self.manual = manual
        self._elapsed = 0.0  # virtual seconds
        self._wall0 = time.monotonic()

    def now(self) -> dt.datetime:
        if not self.manual:
            self._elapsed = (time.monotonic() - self._wall0) * self.speed
        return self.start + dt.timedelta(seconds=self._elapsed)

    def advance(self, virtual_seconds: float) -> dt.datetime:
        if not self.manual:
            raise RuntimeError("only a manual (episode) clock is advanced explicitly")
        self._elapsed += virtual_seconds
        return self.now()

    @property
    def elapsed(self) -> float:
        self.now()
        return self._elapsed
