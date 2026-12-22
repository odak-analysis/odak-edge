"""Measure aisle visits from tracked people, using the caller's frame times."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from math import dist
from typing import Sequence

from shared.config import SiteConfig
from shared.geometry import foot_point, point_in_polygon

from .detect_people import same_region
from .tracking import TrackedPerson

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
    last_person: TrackedPerson
    lost: bool = False
    gap: _Gap | None = None

    def finish(self, aisle_id: str) -> AisleVisit:
        ended_at = self.last_inside if self.gap is None else self.gap.ended_at
        return AisleVisit(aisle_id, ended_at, _elapsed(self.started_at, ended_at))


# COCO joint indices from RTMO. Compare only matching, visible joints.
_ANKLES = (15, 16)
_SHOULDERS_HIPS_ANKLES = (5, 6, 11, 12, 15, 16)


def _joints_near(first: TrackedPerson, second: TrackedPerson,
                 joints: tuple[int, ...], distance: float) -> bool:
    left, right = first.keypoints, second.keypoints
    if left is None or right is None or min(len(left), len(right)) <= max(joints):
        return False
    return all(
        left[i, 2] >= 0.5 and right[i, 2] >= 0.5
        and dist(left[i, :2], right[i, :2]) <= distance
        for i in joints
    )


def _narrower_width(first: TrackedPerson, second: TrackedPerson) -> float:
    return min(first.box[2] - first.box[0], second.box[2] - second.box[0])


def _same_position(previous: TrackedPerson, current: TrackedPerson) -> bool:
    radius = _narrower_width(previous, current) / 2
    if dist(foot_point(previous.box), foot_point(current.box)) <= radius:
        return True
    # Occlusion can shift the box centre even when both feet stay in place.
    return (max(previous.box[0], current.box[0]) < min(previous.box[2], current.box[2])
            and _joints_near(previous, current, _ANKLES, radius))


def _duplicate_pose(first: TrackedPerson, second: TrackedPerson) -> bool:
    # Simultaneous tracks require much closer agreement across the whole body.
    return (same_region(first.box, second.box)
            and _joints_near(first, second, _SHOULDERS_HIPS_ANKLES,
                             _narrower_width(first, second) / 10))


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

    def _resume_lost(self, arrivals: dict[VisitKey, TrackedPerson], time: FrameTime) -> None:
        # Resolve both sides before reassigning so input order cannot break ties.
        matches = [
            (old, new)
            for new, person in arrivals.items() if new[0] not in self._previous_ids
            for old, visit in self._open.items()
            if visit.lost and old[1] == new[1]
            # Sparse frames can hide a long absence even on the first missing frame.
            and _elapsed(visit.last_inside, time) + 1e-9 < self._tolerance
            and _same_position(visit.last_person, person)
        ]
        replacements = Counter(old for old, _ in matches)
        candidates = Counter(new for _, new in matches)
        for old, new in matches:
            if replacements[old] == candidates[new] == 1:
                self._open[new] = self._open.pop(old)

    def update(self, people: Sequence[TrackedPerson], time: FrameTime) -> list[AisleVisit]:
        """Process one frame, including empty frames, in timestamp order."""
        visible: set[int] = set()
        inside: dict[VisitKey, TrackedPerson] = {}
        for person in people:
            visible.add(person.track_id)
            point = foot_point(person.box)
            for aisle in self._aisles:
                if point_in_polygon(point, aisle.polygon):
                    inside[person.track_id, aisle.id] = person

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

        # An existing visit takes precedence only over a new, co-located pose.
        # Two established tracks keep their own visits even when they cross.
        arrivals = {}
        for key, person in list(inside.items()):
            if key in self._open:
                continue
            if any((other.track_id, key[1]) in self._open and _duplicate_pose(person, other)
                   for other in people):
                del inside[key]
            else:
                arrivals[key] = person
        self._resume_lost(arrivals, time)
        self._previous_ids = visible
        for key, person in inside.items():
            if key in self._open:
                visit = self._open[key]
                visit.last_inside = time
                visit.last_person = person
                visit.gap = None
                visit.lost = False
            else:
                self._open[key] = _OpenVisit(started_at=time, last_inside=time, last_person=person)
        return finished

    def finish(self) -> list[AisleVisit]:
        """Close any outstanding visits at the end of the run, once."""
        finished = [visit.finish(aisle_id) for (_, aisle_id), visit in self._open.items()]
        self._open.clear()
        self._previous_ids.clear()
        return finished
