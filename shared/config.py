"""The site settings of the edge configuration: store code and entrance counting line.

The analysis program and the setup tool read the same TOML file. This module only
reads it. Coordinates are pixels of the original video frame.

The entrance line follows the visitor definition of the Statement of Work
(Acceptance Criteria > Metric definitions, "Visitor (entry)"): a counting line with
an inward direction, drawn by the installer (SF1.7, Table 5; FR-37, Table 13).
"""
from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .geometry import Point

DEFAULT_DEAD_BAND = 10.0
DEFAULT_CONFIRM_FRAMES = 3
_STORE_KEYS = frozenset({"id"})
_ENTRANCE_KEYS = frozenset({"line", "inside", "dead_band", "confirm_frames"})


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number, got {value!r}")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite number of 0 or more, got {value!r}")
    return float(value)


def _point(value: Any, name: str) -> Point:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{name} must be a point [x, y], got {value!r}")
    return _number(value[0], name), _number(value[1], name)


def _cross(a: Point, b: Point, p: Point) -> float:
    """Twice the signed area of a, b, p: its sign says on which side of a-b p lies."""
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


@dataclass(frozen=True)
class CountingLine:
    """A line segment at an entrance, with a point that marks the inward side.

    ``dead_band`` is the distance in pixels on each side of the line within which
    a foot point does not change sides. ``confirm_frames`` is the number of
    observations in a row beyond that band after which a person is on a side.
    """

    line: tuple[Point, Point]
    inside: Point
    dead_band: float = DEFAULT_DEAD_BAND
    confirm_frames: int = DEFAULT_CONFIRM_FRAMES

    def __post_init__(self) -> None:
        if not isinstance(self.line, (list, tuple)) or len(self.line) != 2:
            raise ValueError(f"entrance line must be two points, got {self.line!r}")
        ends = tuple(_point(end, "entrance line") for end in self.line)
        if ends[0] == ends[1]:
            raise ValueError(f"the two points of the entrance line must be different, got {ends[0]}")
        object.__setattr__(self, "line", ends)
        object.__setattr__(self, "inside", _point(self.inside, "entrance inside"))
        object.__setattr__(self, "dead_band", _number(self.dead_band, "entrance dead_band"))
        frames = self.confirm_frames
        if isinstance(frames, bool) or not isinstance(frames, int) or frames < 1:
            raise ValueError(f"entrance confirm_frames must be a whole number of 1 or more, got {frames!r}")
        if math.isclose(_cross(*ends, self.inside), 0.0, abs_tol=1e-6):
            raise ValueError(f"entrance inside point {self.inside} must not be on the line")

    def signed_distance(self, p: Point) -> float:
        """Distance of p from the endless line through the segment; positive inside."""
        a, b = self.line
        towards_inside = math.copysign(1.0, _cross(a, b, self.inside))
        return towards_inside * _cross(a, b, p) / math.dist(a, b)

    def crosses_segment(self, p: Point, q: Point) -> bool:
        """Whether the straight path from p to q meets the segment, end points included."""
        a, b = self.line
        ends = _cross(a, b, p), _cross(a, b, q)
        if ends == (0.0, 0.0):  # a path along the line does not cross it
            return False
        return ends[0] * ends[1] <= 0 and _cross(p, q, a) * _cross(p, q, b) <= 0


@dataclass(frozen=True)
class SiteConfig:
    store_id: str
    entrance: CountingLine

    def __post_init__(self) -> None:
        # The server assigns the code; the payload uses the same one (ODK-51).
        if not isinstance(self.store_id, str) or not self.store_id:
            raise ValueError(f"store id must be a non-empty string, got {self.store_id!r}")


def _table(data: Mapping[str, Any], name: str, known: frozenset[str],
           required: tuple[str, ...]) -> Mapping[str, Any]:
    table = data.get(name)
    if not isinstance(table, dict):
        raise ValueError(f"the [{name}] table is missing")
    unknown = sorted(set(table) - known)
    if unknown:
        raise ValueError(f"unknown {name} setting(s): {', '.join(unknown)}")
    for key in required:
        if key not in table:
            raise ValueError(f"{name} {key} is missing")
    return table


def load_site_config(path: Path) -> SiteConfig:
    """Read [store] and [entrance]; other tables belong to other readers."""
    with open(path, "rb") as f:
        data = tomllib.load(f)
    store = _table(data, "store", _STORE_KEYS, ("id",))
    entrance = _table(data, "entrance", _ENTRANCE_KEYS, ("line", "inside"))
    return SiteConfig(store_id=store["id"], entrance=CountingLine(**entrance))
