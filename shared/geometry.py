"""Geometry on the camera image, in pixels of the original video frame."""
from __future__ import annotations

Point = tuple[float, float]


def foot_point(box: tuple[float, float, float, float]) -> Point:
    """Where a tracked person stands: the bottom centre of the box (x1, y1, x2, y2)."""
    x1, _, x2, y2 = box
    return ((x1 + x2) / 2, float(y2))
