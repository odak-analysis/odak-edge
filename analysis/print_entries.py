"""Print the entry events of a video, to check the entrance line against a manual count.

A development script for ODK-46; the full run command comes with ODK-53. Frames are
processed in memory only. The optional local CSV contains only entry times.
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path

import cv2

from shared.config import CountingLine, load_site_config
from shared.geometry import foot_point

from .entries import EntryCounter
from .pipeline import RUNTIMES, open_pipeline

WINDOW = "ODAK entry check"
STOP_KEYS = (ord("q"), ord("Q"), 27)


def video_time(seconds: float) -> str:
    minutes, tenths = divmod(round(seconds * 10), 600)
    return f"{minutes:02d}:{tenths / 10:04.1f}"


def draw_check(frame, line: CountingLine, people):
    """A copy of the frame with the line, its inward side and the foot points."""
    view = frame.copy()
    a, b = (tuple(round(v) for v in end) for end in line.line)
    cv2.line(view, a, b, (0, 255, 255), 2)
    middle = ((a[0] + b[0]) // 2, (a[1] + b[1]) // 2)
    cv2.arrowedLine(view, middle, tuple(round(v) for v in line.inside), (0, 255, 0), 2)
    for person in people:
        cv2.circle(view, tuple(round(v) for v in foot_point(person.box)), 6, (0, 0, 255), -1)
    return view


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m analysis.print_entries", description=__doc__)
    p.add_argument("--config", required=True, type=Path,
                   help="edge TOML with [detector], [tracker], [store] and [entrance]")
    p.add_argument("--input", required=True, type=Path, help="video file to read")
    p.add_argument("--runtime", choices=RUNTIMES, default="cpu", help="run the detector on the cpu or gpu")
    p.add_argument("--start-seconds", type=float, default=0.0, help="time in the video to start from")
    p.add_argument("--end-seconds", type=float, help="time in the video to stop at")
    p.add_argument("--show", action="store_true", help="show the line and the foot points in a window")
    p.add_argument("--csv", type=Path, metavar="PATH", help="write entry times to a local CSV")
    return p


def _run(args: argparse.Namespace) -> int:
    start, end = args.start_seconds, args.end_seconds
    if not math.isfinite(start) or start < 0:
        raise ValueError("--start-seconds must be a finite, nonnegative number")
    if end is not None and not end > start:
        raise ValueError("--end-seconds must be after --start-seconds")
    line = load_site_config(args.config).entrance
    if not args.input.is_file():
        raise FileNotFoundError(f"video not found: {args.input}")
    video = cv2.VideoCapture(str(args.input))
    processed = entries = 0
    entry_times = [] if args.csv is not None else None
    try:
        fps = video.get(cv2.CAP_PROP_FPS)
        if not video.isOpened() or not fps > 0:
            raise ValueError(f"cannot open video: {args.input}")
        first = round(start * fps)
        stop = None if end is None else round(end * fps)
        with open_pipeline(args.config, args.runtime) as pipeline:
            tracker = pipeline.config.tracker
            counter = EntryCounter(line, forget_after=tracker.max_age + tracker.min_hits)
            if first:
                video.set(cv2.CAP_PROP_POS_FRAMES, first)
            while stop is None or first + processed < stop:
                ok, frame = video.read()
                if not ok:
                    break
                people = pipeline.process(frame)
                for event in counter.update(people, (first + processed) / fps):
                    entries += 1
                    print(f"entry at {video_time(event.time)}")
                    if entry_times is not None:
                        entry_times.append(event.time)
                processed += 1
                if args.show:
                    cv2.imshow(WINDOW, draw_check(frame, line, people))
                    if cv2.waitKey(1) & 0xFF in STOP_KEYS:
                        break
        if not processed:
            raise ValueError(f"no frame to read from {start}s in {args.input}")
    finally:
        video.release()
        if args.show:
            cv2.destroyAllWindows()
    print(f"{entries} entries in {processed} frames")
    if entry_times is not None:
        with args.csv.open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(("start_s",))
            writer.writerows((time,) for time in entry_times)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except (ValueError, OSError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
