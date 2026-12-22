"""Measure aisle visits from tracked people, using the caller's frame times."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from math import dist
from typing import Sequence

from shared.config import SiteConfig
from shared.geometry import foot_point, point_in_polygon

from .tracking import TrackedPerson
from .tracking.types import Box

VisitKey = tuple[int, str]

FrameTime = datetime | float


def _elapsed(start: FrameTime, end: FrameTime) -> float:
    if isinstance(start, datetime) and isinstance(end, datetime):
        if start.utcoffset() is not None and end.utcoffset() is not None:
            # Subtract instants, including when a store's clock moves back.
            return (end.astimezone(UTC) - start.astimezone(UTC)).total_seconds()
        return (end - start).total_seconds()
    if isinstance(start, datetime) or isinstance(end, datetime):
        raise TypeError("use the same frame time type throughout a run")
    return end - start


@dataclass(frozen=True)
class AisleVisit:
    """A finished visit. No track identifier leaves the counter."""

    aisle_id: str
    ended_at: FrameTime
    duration_seconds: float


@dataclass(frozen=True)
class _Gap:
    started_at: FrameTime
    ended_at: FrameTime  # the visit's end if we do not see a return in time


@dataclass
class _OpenVisit:
    started_at: FrameTime
    last_inside: FrameTime
    box: Box
    lost: bool = False
    gap: _Gap | None = None

    def finish(self, aisle_id: str) -> AisleVisit:
        ended_at = self.last_inside if self.gap is None else self.gap.ended_at
        return AisleVisit(aisle_id, ended_at, _elapsed(self.started_at, ended_at))


def _same_position(previous: Box, current: Box) -> bool:
    # Scale with the person in the image, using the narrower box as a guard.
    width = min(previous[2] - previous[0], current[2] - current[0])
    return dist(foot_point(previous), foot_point(current)) <= width / 2


class AisleDwellCounter:
    """Maintain one visit per temporary track and aisle.

    A point on the boundary is inside. A track first seen inside starts a
    visit there. A lost track can resume under a unique nearby replacement ID.
    """

    def __init__(self, site: SiteConfig) -> None:
        self._aisles = site.aisles
        self._tolerance = site.visit_gap_seconds
        self._open: dict[VisitKey, _OpenVisit] = {}
        self._previous_ids: set[int] = set()

    def _resume_lost(self, arrivals: dict[VisitKey, Box], time: FrameTime) -> None:
        # Resolve both sides before reassigning so input order cannot break ties.
        matches = [
            (old, new)
            for new, box in arrivals.items() if new[0] not in self._previous_ids
            for old, visit in self._open.items()
            if visit.lost and old[1] == new[1]
            # Sparse frames can hide a long absence even on the first missing frame.
            and _elapsed(visit.last_inside, time) + 1e-9 < self._tolerance
            and _same_position(visit.box, box)
        ]
        replacements = Counter(old for old, _ in matches)
        candidates = Counter(new for _, new in matches)
        for old, new in matches:
            if replacements[old] == candidates[new] == 1:
                self._open[new] = self._open.pop(old)

    def update(self, people: Sequence[TrackedPerson], time: FrameTime) -> list[AisleVisit]:
        """Process one frame, including empty frames, in timestamp order."""
        visible: set[int] = set()
        inside: dict[VisitKey, Box] = {}
        for person in people:
            visible.add(person.track_id)
            point = foot_point(person.box)
            for aisle in self._aisles:
                if point_in_polygon(point, aisle.polygon):
                    inside[person.track_id, aisle.id] = person.box

        finished = []
        for key, visit in list(self._open.items()):
            track_id, aisle_id = key
            if key not in inside and visit.gap is None:
                visit.lost = track_id not in visible
                ended_at = visit.last_inside if visit.lost else time
                visit.gap = _Gap(started_at=time, ended_at=ended_at)
            if track_id in visible:
                visit.lost = False
            # A fractional video timestamp can round just below the exact threshold.
            if visit.gap is not None and _elapsed(visit.gap.started_at, time) + 1e-9 >= self._tolerance:
                finished.append(visit.finish(aisle_id))
                del self._open[key]

        arrivals = {key: box for key, box in inside.items() if key not in self._open}
        self._resume_lost(arrivals, time)
        self._previous_ids = visible
        for key, box in inside.items():
            if key in self._open:
                visit = self._open[key]
                visit.last_inside = time
                visit.box = box
                visit.gap = None
                visit.lost = False
            else:
                self._open[key] = _OpenVisit(started_at=time, last_inside=time, box=box)
        return finished

    def finish(self) -> list[AisleVisit]:
        """Close any outstanding visits at the end of the run, once."""
        finished = [visit.finish(aisle_id) for (_, aisle_id), visit in self._open.items()]
        self._open.clear()
        self._previous_ids.clear()
        return finished
