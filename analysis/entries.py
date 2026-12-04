"""Count visitor entries: tracked people crossing the entrance line inwards.

Rules from the Statement of Work: a visitor is counted when a track crosses the
entrance counting line inwards (FR-05, Scope of Work, Table 8; Acceptance
Criteria > Metric definitions, "Visitor (entry)"); someone who leaves and comes
back is counted again, and track numbers stay in memory (PC-1, Scope of Work).
Every tracked person is treated as a customer for now (FR-12, Scope of Work, Table 10,
is not built yet).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

from shared.config import CountingLine
from shared.geometry import Point, foot_point

from .tracking import TrackedPerson

# The tracker's default max_age + min_hits: the longest a returning track stays unseen.
DEFAULT_FORGET_AFTER = 33


@dataclass(frozen=True)
class EntryEvent:
    """One entry. The time is the one the caller gave for the frame."""

    time: datetime | float


@dataclass
class _Track:
    last_seen: int
    last_outside: Point | None = None  # set while the person is on the outer side
    run_side: int = 0  # +1 inside, -1 outside, 0 in the dead band
    run_length: int = 0
    run_start: Point | None = None
    run_time: datetime | float | None = None


class EntryCounter:
    """Follows each track from side to side, one frame at a time.

    A person is outside or inside only after ``confirm_frames`` observations in a row
    with the foot point at least the dead band away from the line, because a box can
    jump for a frame or two when the feet are hidden. An entry is a change from outside
    to inside along a path that meets the line segment, so a track first seen inside is
    not counted. Its time is that of the first of the confirming frames.
    """

    def __init__(self, line: CountingLine, forget_after: int = DEFAULT_FORGET_AFTER) -> None:
        if forget_after < 1:
            raise ValueError(f"forget_after must be >= 1, got {forget_after}")
        self._line = line
        self._forget_after = forget_after
        self._tracks: dict[int, _Track] = {}
        self._frame = 0

    @property
    def tracks_in_memory(self) -> int:
        return len(self._tracks)

    def update(self, people: Sequence[TrackedPerson], time: datetime | float) -> list[EntryEvent]:
        """Take one frame. Call it for every frame, also when nobody was tracked."""
        self._frame += 1
        self._tracks = {number: track for number, track in self._tracks.items()
                        if self._frame - track.last_seen <= self._forget_after}
        events = []
        for person in people:
            track = self._tracks.setdefault(person.track_id, _Track(self._frame))
            track.last_seen = self._frame
            entered_at = self._entry_time(track, foot_point(person.box), time)
            if entered_at is not None:
                events.append(EntryEvent(entered_at))
        return events

    def _entry_time(self, track: _Track, point: Point,
                    time: datetime | float) -> datetime | float | None:
        distance = self._line.signed_distance(point)
        if abs(distance) < self._line.dead_band or distance == 0:
            track.run_side = 0
            return None
        side = 1 if distance > 0 else -1
        if side != track.run_side:
            track.run_side, track.run_length = side, 0
            track.run_start, track.run_time = point, time
        track.run_length += 1
        if track.run_length < self._line.confirm_frames:
            return None
        if side < 0:
            track.last_outside = point
            return None
        came_from, track.last_outside = track.last_outside, None
        if came_from is None or not self._line.crosses_segment(came_from, track.run_start):
            return None
        return track.run_time
