"""Geometry on the camera image, in pixels of the original video frame."""
from __future__ import annotations

from itertools import pairwise
from typing import Sequence

Point = tuple[float, float]


def foot_point(box: tuple[float, float, float, float]) -> Point:
    """Where a tracked person stands: the bottom centre of the box (x1, y1, x2, y2)."""
    x1, _, x2, y2 = box
    return ((x1 + x2) / 2, float(y2))


def cross(a: Point, b: Point, p: Point) -> float:
    """Twice the signed area of a, b, p, with a sign for the side of a-b."""
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def _within_segment_bounds(a: Point, b: Point, point: Point) -> bool:
    x, y = point
    return min(a[0], b[0]) <= x <= max(a[0], b[0]) and min(a[1], b[1]) <= y <= max(a[1], b[1])


def _segments_intersect(a: Point, b: Point, c: Point, d: Point) -> bool:
    abc, abd = cross(a, b, c), cross(a, b, d)
    cda, cdb = cross(c, d, a), cross(c, d, b)
    if abc * abd < 0 and cda * cdb < 0:
        return True
    return (
        (abc == 0 and _within_segment_bounds(a, b, c))
        or (abd == 0 and _within_segment_bounds(a, b, d))
        or (cda == 0 and _within_segment_bounds(c, d, a))
        or (cdb == 0 and _within_segment_bounds(c, d, b))
    )


def is_simple_polygon(polygon: Sequence[Point]) -> bool:
    """Check that the vertices form a nonzero area without crossing edges."""
    if len(polygon) < 3 or len(set(polygon)) != len(polygon):
        return False

    edges = tuple(pairwise((*polygon, polygon[0])))
    for i, (a, b) in enumerate(edges):
        # Compare non-adjacent edges. The first and last also share a vertex.
        stop = len(edges) - 1 if i == 0 else len(edges)
        if any(_segments_intersect(a, b, c, d) for c, d in edges[i + 2:stop]):
            return False
    return sum(cross(polygon[0], a, b) for a, b in edges) != 0


def point_in_polygon(point: Point, polygon: Sequence[Point]) -> bool:
    """Check a point against a simple polygon, with the boundary included."""
    _, y = point
    inside = False
    for a, b in pairwise((*polygon, polygon[0])):
        side = cross(a, b, point)
        if side == 0 and _within_segment_bounds(a, b, point):
            return True
        # A horizontal ray to the right crosses this edge. Count vertices once.
        if (a[1] > y) != (b[1] > y) and (side > 0) == (b[1] > a[1]):
            inside = not inside
    return inside
