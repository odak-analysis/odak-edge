"""Print aisle visits from a video for comparison with manual timings."""
from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path

import cv2
import numpy as np

from shared.config import load_site_config
from shared.geometry import foot_point, point_in_polygon

from .benchmark.clip import check_intervals, open_segment, read_clip_info
from .dwell import AisleDwellCounter, AisleVisit
from .pipeline import RUNTIMES, open_pipeline

WINDOW = "ODAK - ODK-52 aisle dwell preview"
AISLE_COLOR = (0, 220, 255)


class _Preview:
    def __init__(self, fps: float) -> None:
        self._playing = False
        self._frame_delay = max(1, round(1000 / fps))

    def show(self, view, *, finished: bool = False) -> bool:
        width = min(1100, view.shape[1])
        if width < view.shape[1]:
            height = round(view.shape[0] * width / view.shape[1])
            view = cv2.resize(view, (width, height), interpolation=cv2.INTER_AREA)
        cv2.imshow(WINDOW, view)
        while True:
            key = cv2.waitKey(self._frame_delay if self._playing and not finished else 50) & 0xFF
            try:
                visible = cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) >= 1
            except cv2.error:
                return False
            if not visible or key in (ord("q"), ord("Q"), 27):
                return False
            if finished:
                continue
            if key == ord(" "):
                self._playing = not self._playing
            if self._playing or key in (ord("n"), ord("N")):
                return True

    def close(self) -> None:
        cv2.destroyAllWindows()


def _draw_preview(frame, aisles, people, time, count, latest, *, finished=False):
    view = frame.copy()

    def label(text, position):
        cv2.putText(view, text, position, cv2.FONT_HERSHEY_SIMPLEX, 1.05, (0, 0, 0), 5)
        cv2.putText(view, text, position, cv2.FONT_HERSHEY_SIMPLEX, 1.05, (255, 255, 255), 2)

    for aisle in aisles:
        vertices = np.array([(round(x), round(y)) for x, y in aisle.polygon], dtype=np.int32)
        cv2.polylines(view, [vertices], True, AISLE_COLOR, 5, cv2.LINE_AA)
        x, y = vertices[0]
        label(aisle.id, (x + 7, y - 8))
    for person in people:
        point = foot_point(person.box)
        inside = any(point_in_polygon(point, aisle.polygon) for aisle in aisles)
        center = tuple(round(coordinate) for coordinate in point)
        cv2.circle(view, center, 12, (0, 0, 0), -1, cv2.LINE_AA)
        color = (100, 245, 65) if inside else (190, 110, 255)
        cv2.circle(view, center, 8, color, -1, cv2.LINE_AA)

    status = "Finished" if finished else f"Video {time:.3f} s"
    label(f"{status}   |   {count} closed visits", (20, 43))
    if latest is not None:
        label(f"Latest: {latest.aisle_id}   {latest.duration_seconds:.3f} s"
              f"   (exit {latest.ended_at:.3f} s)", (20, 87))
    controls = "Q / Esc: close" if finished else "Space: play / pause    N: next frame    Q / Esc: close"
    label(controls, (20, view.shape[0] - 21))
    return view


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m analysis.print_dwell", description=__doc__)
    parser.add_argument("--config", required=True, type=Path, help="edge TOML with aisle areas")
    parser.add_argument("--input", required=True, type=Path, help="video file to read")
    parser.add_argument("--runtime", choices=RUNTIMES, default="cpu", help="detector runtime")
    parser.add_argument("--start-seconds", type=float, default=0.0, help="start at this video time")
    parser.add_argument("--end-seconds", type=float, help="stop before this video time")
    parser.add_argument("--show", action="store_true", help="preview the aisle polygon and foot points")
    parser.add_argument("--csv", type=Path, metavar="PATH", help="write aisle visits to a local CSV")
    return parser


def _print_visits(visits: list[AisleVisit]) -> int:
    for visit in visits:
        print(f"aisle {visit.aisle_id} ended at {visit.ended_at:.3f} s, "
              f"duration {visit.duration_seconds:.3f} s")
    return len(visits)


def _run(args: argparse.Namespace) -> int:
    site = load_site_config(args.config)
    if not site.aisles:
        raise ValueError("configure at least one [[aisles]] area")
    info = read_clip_info(args.input)
    if not math.isfinite(info.fps) or info.fps <= 0:
        raise ValueError(f"invalid frame rate for {args.input}")
    start, end = args.start_seconds, args.end_seconds
    if not math.isfinite(start) or (end is not None and not math.isfinite(end)):
        raise ValueError("video times must be finite")
    check_intervals(info, [(start, end)])
    first = round(start * info.fps)
    preview = _Preview(info.fps) if args.show else None
    counter = AisleDwellCounter(site)
    frames = visits = 0
    csv_visits = [] if args.csv is not None else None
    latest = None
    interrupted = stopped = False
    try:
        with open_pipeline(args.config, args.runtime) as pipeline:
            segment = open_segment(args.input, start, end)
            try:
                for frame in segment:
                    time = (first + frames) / info.fps
                    people = pipeline.process(frame)
                    closed = counter.update(people, time)
                    visits += _print_visits(closed)
                    if csv_visits is not None:
                        csv_visits.extend(closed)
                    frames += 1
                    if closed:
                        latest = closed[-1]
                    if preview is not None:
                        view = _draw_preview(frame, site.aisles, people, time, visits, latest)
                        if not preview.show(view):
                            stopped = True
                            break
            except KeyboardInterrupt:
                interrupted = True
            finally:
                segment.close()
        if not frames and not interrupted:
            raise ValueError(f"no frame to read from {start}s in {args.input}")
        closed = counter.finish()
        visits += _print_visits(closed)
        print(f"{visits} aisle visits in {frames} frames")
        if csv_visits is not None:
            csv_visits.extend(closed)
            with args.csv.open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(("aisle_id", "start_s", "end_s", "duration_s"))
                for visit in csv_visits:
                    end_s = visit.ended_at
                    duration_s = visit.duration_seconds
                    writer.writerow((visit.aisle_id, end_s - duration_s, end_s, duration_s))
        if preview is not None and not stopped and not interrupted:
            latest = closed[-1] if closed else latest
            view = _draw_preview(frame, site.aisles, people, time, visits, latest, finished=True)
            preview.show(view, finished=True)
        return 130 if interrupted else 0
    finally:
        if preview is not None:
            preview.close()


def main(argv: list[str] | None = None) -> int:
    try:
        return _run(_parser().parse_args(argv))
    except (ValueError, OSError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
