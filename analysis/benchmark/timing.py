"""Per-frame timing loop. Reading (decoding) a frame counts as part of its time;
opening the video and seeking to an interval do not, because a live camera stream
has neither."""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Iterator, Sequence, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class Measurement:
    frame_seconds: list[float]
    passes: int
    started_at: datetime
    ended_at: datetime


def measure(
    segments: Sequence[Callable[[], Iterator[T]]],
    process: Callable[[T], object],
    min_seconds: float,
    clock: Callable[[], float] = time.perf_counter,
    now: Callable[[], datetime] = datetime.now,
) -> Measurement:
    """Run ``process`` over the frames of each segment, in order, and time every frame.

    Calling a segment opens it and is not timed; the time of the first frame starts
    after that. All segments are read at least once completely. After that they are
    read again from the first one until the measured frame time adds up to
    ``min_seconds``; the last pass may end early. Each segment is closed when the loop
    is done with it. The process-return value is dropped: nothing about the frames is kept.
    """
    frame_seconds: list[float] = []
    measured = 0.0
    passes = 0
    started_at = now()
    while True:
        got_frame = False
        stop = False
        for open_segment in segments:
            frames = open_segment()
            try:
                previous = clock()
                for frame in frames:
                    got_frame = True
                    process(frame)
                    end = clock()
                    frame_seconds.append(end - previous)
                    measured += end - previous
                    previous = end
                    if passes >= 1 and measured >= min_seconds:
                        stop = True
                        break
            finally:
                close = getattr(frames, "close", None)
                if close is not None:
                    close()
            if stop:
                break
        if not got_frame:
            raise ValueError("source gave no frames")
        passes += 1
        if measured >= min_seconds:
            break
    return Measurement(frame_seconds, passes, started_at, now())
