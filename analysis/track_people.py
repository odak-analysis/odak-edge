"""Run detection and tracking on a video and show the track numbers in the debug view.

Frames are read and processed in memory. Track numbers appear only in the window;
the console gets the number of processed frames and nothing else.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import cv2

from .pipeline import RUNTIMES, open_pipeline
from .tracking.debug_view import draw_tracks

WINDOW = "ODAK debug view: temporary track numbers"
STOP_KEYS = (ord("q"), ord("Q"), 27)


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m analysis.track_people", description=__doc__)
    p.add_argument("--config", required=True, type=Path, help="edge TOML with [detector] and [tracker]")
    p.add_argument("--input", required=True, type=Path, help="video file to read")
    p.add_argument("--runtime", choices=RUNTIMES, default="cpu", help="run the detector on the cpu or gpu")
    p.add_argument("--start-seconds", type=float, default=0.0, help="time in the video to start from")
    return p


def _run(args: argparse.Namespace) -> int:
    if not math.isfinite(args.start_seconds) or args.start_seconds < 0:
        raise ValueError("--start-seconds must be a finite, nonnegative number")
    if not args.input.is_file():
        raise FileNotFoundError(f"video not found: {args.input}")
    video = cv2.VideoCapture(str(args.input))
    if not video.isOpened():
        raise ValueError(f"cannot open video: {args.input}")
    processed = 0
    try:
        with open_pipeline(args.config, args.runtime) as pipeline:
            if args.start_seconds:
                video.set(cv2.CAP_PROP_POS_FRAMES, round(args.start_seconds * video.get(cv2.CAP_PROP_FPS)))
            while True:
                ok, frame = video.read()
                if not ok:
                    if not processed:
                        raise ValueError(f"no frame to read from {args.start_seconds}s in {args.input}")
                    break
                people = pipeline.process(frame)
                processed += 1
                cv2.imshow(WINDOW, draw_tracks(frame, people))
                if cv2.waitKey(1) & 0xFF in STOP_KEYS:
                    break
    finally:
        video.release()
        cv2.destroyAllWindows()
    print(f"{processed} frames processed")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except (ValueError, FileNotFoundError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
