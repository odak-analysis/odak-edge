"""The store, entrance line and aisle areas of the edge configuration.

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
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .geometry import Point, cross, is_simple_polygon

DEFAULT_DEAD_BAND = 10.0
DEFAULT_CONFIRM_FRAMES = 3
DEFAULT_VISIT_GAP_SECONDS = 1.5
_STORE_KEYS = frozenset({"id", "time_zone"})
_ENTRANCE_KEYS = frozenset({"line", "inside", "dead_band", "confirm_frames"})
_AISLE_KEYS = frozenset({"id", "polygon", "coordinate_space"})
_DWELL_KEYS = frozenset({"visit_gap_seconds"})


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
        if math.isclose(cross(*ends, self.inside), 0.0, abs_tol=1e-6):
            raise ValueError(f"entrance inside point {self.inside} must not be on the line")

    def signed_distance(self, p: Point) -> float:
        """Distance of p from the endless line through the segment; positive inside."""
        a, b = self.line
        towards_inside = math.copysign(1.0, cross(a, b, self.inside))
        return towards_inside * cross(a, b, p) / math.dist(a, b)

    def crosses_segment(self, p: Point, q: Point) -> bool:
        """Whether the straight path from p to q meets the segment, end points included."""
        a, b = self.line
        ends = cross(a, b, p), cross(a, b, q)
        if ends == (0.0, 0.0):  # a path along the line does not cross it
            return False
        return ends[0] * ends[1] <= 0 and cross(p, q, a) * cross(p, q, b) <= 0


@dataclass(frozen=True)
class AisleArea:
    """An ID and ordered floor polygon in original-frame pixels."""

    id: str
    polygon: tuple[Point, ...]
    coordinate_space: str = "frame_pixels"

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError(f"aisle id must be a non-empty string, got {self.id!r}")
        if self.coordinate_space != "frame_pixels":
            raise ValueError(f"aisle {self.id!r} coordinate_space must be 'frame_pixels'")
        if not isinstance(self.polygon, (tuple, list)):
            raise ValueError(f"aisle {self.id!r} polygon must be a list of points")
        polygon = tuple(_point(p, f"aisle {self.id!r} polygon") for p in self.polygon)
        if not is_simple_polygon(polygon):
            raise ValueError(f"aisle {self.id!r} polygon must be a simple polygon with nonzero area")
        object.__setattr__(self, "polygon", polygon)


@dataclass(frozen=True)
class SiteConfig:
    store_id: str
    entrance: CountingLine
    aisles: tuple[AisleArea, ...] = ()
    visit_gap_seconds: float = DEFAULT_VISIT_GAP_SECONDS
    time_zone: str | None = None  # IANA name; dates and hours of the totals are in this zone

    def __post_init__(self) -> None:
        # The server assigns the code; the payload uses the same one (ODK-51).
        if not isinstance(self.store_id, str) or not self.store_id:
            raise ValueError(f"store id must be a non-empty string, got {self.store_id!r}")
        if self.time_zone is not None:
            try:
                ZoneInfo(self.time_zone)
            except (ValueError, TypeError, ZoneInfoNotFoundError):
                raise ValueError(f"unknown time zone: {self.time_zone!r}") from None
        object.__setattr__(self, "aisles", _unique_aisles(tuple(self.aisles)))
        object.__setattr__(self, "visit_gap_seconds",
                           _number(self.visit_gap_seconds, "dwell visit_gap_seconds"))


def _table(data: Mapping[str, Any], name: str, known: frozenset[str],
           required: tuple[str, ...] = ()) -> Mapping[str, Any]:
    table = data.get(name)
    if not isinstance(table, dict):
        raise ValueError(f"the [{name}] table is missing or invalid")
    return _settings(table, name, known, required)


def _settings(table: Mapping[str, Any], name: str, known: frozenset[str],
              required: tuple[str, ...]) -> Mapping[str, Any]:
    unknown = sorted(set(table) - known)
    if unknown:
        raise ValueError(f"unknown {name} setting(s): {', '.join(unknown)}")
    for key in required:
        if key not in table:
            raise ValueError(f"{name} {key} is missing")
    return table


def _unique_aisles(aisles: tuple[AisleArea, ...]) -> tuple[AisleArea, ...]:
    if len({aisle.id for aisle in aisles}) != len(aisles):
        raise ValueError("aisle ids must be unique")
    return aisles


def _aisle_areas(data: Mapping[str, Any]) -> tuple[AisleArea, ...]:
    rows = data.get("aisles", [])
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("aisles must be an array of [[aisles]] tables")
    return tuple(
        AisleArea(**_settings(row, f"aisles[{i}]", _AISLE_KEYS, ("id", "polygon")))
        for i, row in enumerate(rows, start=1)
    )


def _counting_line(data: Mapping[str, Any]) -> CountingLine:
    entrance = _table(data, "entrance", _ENTRANCE_KEYS, ("line", "inside"))
    return CountingLine(**entrance)


def site_config_from_mapping(data: Mapping[str, Any]) -> SiteConfig:
    """Validate the settings used by entry counting and aisle dwell."""
    store = _table(data, "store", _STORE_KEYS, ("id",))
    entrance = _counting_line(data)
    dwell = _table(data, "dwell", _DWELL_KEYS) if "dwell" in data else {}
    return SiteConfig(store_id=store["id"], entrance=entrance, aisles=_aisle_areas(data),
                      time_zone=store.get("time_zone"), **dwell)


def load_site_config(path: Path) -> SiteConfig:
    """Read [store], [entrance], and optional [dwell] and [[aisles]] settings."""
    with open(path, "rb") as f:
        return site_config_from_mapping(tomllib.load(f))


def load_site_geometry(path: Path) -> tuple[CountingLine | None, tuple[AisleArea, ...]]:
    """Read existing drawing geometry, including a site with no entrance drawn yet."""
    with open(path, "rb") as f:
        data = tomllib.load(f)
    aisles = _unique_aisles(_aisle_areas(data))
    entrance = _counting_line(data) if "entrance" in data else None
    return entrance, aisles
