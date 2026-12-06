"""Measure aisle visits from tracked people, using the caller's frame times."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Sequence

from shared.config import SiteConfig
from shared.geometry import foot_point, point_in_polygon

from .tracking import TrackedPerson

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
    gap: _Gap | None = None

    def finish(self, aisle_id: str) -> AisleVisit:
        ended_at = self.last_inside if self.gap is None else self.gap.ended_at
        return AisleVisit(aisle_id, ended_at, _elapsed(self.started_at, ended_at))


class AisleDwellCounter:
    """Maintain one visit per temporary track and aisle.

    A point on the boundary is inside. A track first seen inside starts a
    visit there. A short gap only joins observations of the same track ID.
    """

    def __init__(self, site: SiteConfig) -> None:
        self._aisles = site.aisles
        self._tolerance = site.visit_gap_seconds
        self._open: dict[tuple[int, str], _OpenVisit] = {}

    def update(self, people: Sequence[TrackedPerson], time: FrameTime) -> list[AisleVisit]:
        """Process one frame, including empty frames, in timestamp order."""
        visible: set[int] = set()
        inside: dict[tuple[int, str], None] = {}
        for person in people:
            visible.add(person.track_id)
            point = foot_point(person.box)
            for aisle in self._aisles:
                if point_in_polygon(point, aisle.polygon):
                    inside[person.track_id, aisle.id] = None

        finished = []
        for key, visit in list(self._open.items()):
            track_id, aisle_id = key
            if key not in inside and visit.gap is None:
                ended_at = time if track_id in visible else visit.last_inside
                visit.gap = _Gap(started_at=time, ended_at=ended_at)
            # A fractional video timestamp can round just below the exact threshold.
            if visit.gap is not None and _elapsed(visit.gap.started_at, time) + 1e-9 >= self._tolerance:
                finished.append(visit.finish(aisle_id))
                del self._open[key]
            elif key in inside:
                visit.last_inside = time
                visit.gap = None
                del inside[key]

        for key in inside:
            self._open[key] = _OpenVisit(started_at=time, last_inside=time)
        return finished

    def finish(self) -> list[AisleVisit]:
        """Close any outstanding visits at the end of the run, once."""
        finished = [visit.finish(aisle_id) for (_, aisle_id), visit in self._open.items()]
        self._open.clear()
        return finished
