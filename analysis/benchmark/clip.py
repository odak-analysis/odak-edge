"""Read a test clip, or intervals of it, frame by frame, in memory only."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np

Interval = tuple[float, "float | None"]


@dataclass(frozen=True)
class ClipInfo:
    width: int
    height: int
    fps: float
    frame_count: int


def _open(path: Path) -> cv2.VideoCapture:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        cap.release()
        raise ValueError(f"cannot open video: {path}")
    return cap


def read_clip_info(path: Path) -> ClipInfo:
    cap = _open(path)
    try:
        return ClipInfo(
            width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            fps=float(cap.get(cv2.CAP_PROP_FPS)),
            frame_count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
        )
    finally:
        cap.release()


def check_intervals(info: ClipInfo, intervals: Sequence[Interval]) -> None:
    """Raise ``ValueError`` for an interval that is empty or not inside the clip."""
    duration = info.frame_count / info.fps
    for start_s, end_s in intervals:
        if start_s < 0:
            raise ValueError(f"segment start must be >= 0, got {start_s}")
        if end_s is not None and end_s <= start_s:
            raise ValueError(f"segment end ({end_s}) must be after its start ({start_s})")
        if round(start_s * info.fps) >= info.frame_count:
            raise ValueError(f"segment start {start_s}s is outside the clip ({duration:.2f} s)")
        if end_s is not None and end_s > duration:
            raise ValueError(f"segment end {end_s}s is beyond the end of the clip ({duration:.2f} s)")


class SegmentReader:
    """Frames of one interval. The video is opened and positioned when this is created,
    so opening and seeking are never part of the time of a frame."""

    def __init__(self, path: Path, start_s: float = 0.0, end_s: float | None = None) -> None:
        self._cap = _open(path)
        fps = float(self._cap.get(cv2.CAP_PROP_FPS))
        self._index = round(start_s * fps)
        self._stop = None if end_s is None else round(end_s * fps)
        if self._index:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, self._index)

    def __iter__(self) -> "SegmentReader":
        return self

    def __next__(self) -> np.ndarray:
        if self._cap is None or (self._stop is not None and self._index >= self._stop):
            self.close()
            raise StopIteration
        ok, frame = self._cap.read()
        if not ok:
            self.close()
            raise StopIteration
        self._index += 1
        return frame

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None


def open_segment(path: Path, start_s: float = 0.0, end_s: float | None = None) -> SegmentReader:
    """Open the clip at ``start_s``; frames run up to (not including) ``end_s``, or to the end."""
    return SegmentReader(Path(path), start_s, end_s)
