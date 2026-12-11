"""Draw the entrance line and aisle areas on a recorded camera frame."""
from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

import cv2
import numpy as np

from analysis.benchmark.clip import check_intervals, open_segment, read_clip_info
from shared.config import AisleArea, CountingLine, load_site_geometry
from shared.config_writer import save_site_geometry
from shared.geometry import Point, is_simple_polygon, point_in_polygon

WINDOW = "ODAK - ODK-62 setup"
ENTRANCE = (255, 210, 80)
AISLE = (0, 212, 250)
SELECTED = (90, 235, 130)
DRAFT = (255, 154, 224)


@dataclass(frozen=True)
class PreviewScale:
    """Project clicks and overlays between a resized frame and its source pixels."""

    source_width: int
    source_height: int
    width: int
    height: int

    @classmethod
    def fit(cls, width: int, height: int) -> PreviewScale:
        scale = min(1.0, 1100 / width, 620 / height)
        return cls(width, height, max(1, round(width * scale)), max(1, round(height * scale)))

    def original(self, x: int, y: int) -> tuple[int, int] | None:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return None
        return (
            round(x * (self.source_width - 1) / max(1, self.width - 1)),
            round(y * (self.source_height - 1) / max(1, self.height - 1)),
        )

    def display(self, point: Point) -> tuple[int, int]:
        x, y = point
        return (
            round(x * (self.width - 1) / max(1, self.source_width - 1)),
            round(y * (self.height - 1) / max(1, self.source_height - 1)),
        )


@dataclass
class Editor:
    entrance: CountingLine | None
    aisles: dict[str, AisleArea]
    selected: str | None = None
    mode: str | None = None
    vertices: list[Point] = field(default_factory=list)
    redraw_id: str | None = None
    notice: str = "Click an aisle to select it, or choose a drawing tool."

    def begin(self, mode: str, redraw_id: str | None = None) -> None:
        self.mode = mode
        self.redraw_id = redraw_id
        self.vertices.clear()
        self.notice = "Click the first point."

    def cancel(self) -> None:
        self.mode = self.redraw_id = None
        self.vertices.clear()
        self.notice = "Drawing cancelled."

    def click(self, point: Point) -> None:
        if self.mode is None:
            self.selected = next(
                (aisle.id for aisle in reversed(tuple(self.aisles.values()))
                 if point_in_polygon(point, aisle.polygon)),
                None,
            )
            self.notice = f"Selected {self.selected}." if self.selected else "Selection cleared."
            return
        if self.mode == "aisle":
            self.vertices.append(point)
            self.notice = f"{len(self.vertices)} vertices. Enter closes the polygon."
            return
        if len(self.vertices) == 3:
            self.notice = "Use Backspace to undo the last point."
            return
        self.vertices.append(point)
        if len(self.vertices) == 1:
            self.notice = "Click the other endpoint."
        elif len(self.vertices) == 2:
            self.notice = "Click a point on the inward side."
        else:
            start, end, inside = self.vertices
            if self.entrance is None:
                self.entrance = CountingLine((start, end), inside)
            else:
                self.entrance = replace(self.entrance, line=(start, end), inside=inside)
            self.mode = None
            self.vertices.clear()
            self.notice = "Entrance drawn. Press S to save."

    def undo(self) -> None:
        if self.vertices:
            self.vertices.pop()
            self.notice = "Last point removed. Click to continue."

    def finish_aisle(self, aisle_id: str) -> None:
        if self.redraw_id is None and aisle_id in self.aisles:
            raise ValueError("Aisle ID already exists. Select that aisle and press R to redraw.")
        aisle = AisleArea(aisle_id, tuple(self.vertices))
        self.aisles[aisle.id] = aisle
        self.selected = aisle.id
        self.mode = self.redraw_id = None
        self.vertices.clear()
        self.notice = f"{aisle.id} drawn. Press S to save."

    def delete_selected(self) -> None:
        if self.selected is not None:
            del self.aisles[self.selected]
            self.selected = None
            self.notice = "Aisle removed from the drawing. Press S to save."


def _draw(frame: np.ndarray, scale: PreviewScale, editor: Editor) -> np.ndarray:
    resized = cv2.resize(frame, (scale.width, scale.height), interpolation=cv2.INTER_AREA)
    view = cv2.copyMakeBorder(
        resized, 0, 104, 0, max(0, 820 - scale.width), cv2.BORDER_CONSTANT, value=(26, 25, 23)
    )
    for aisle in editor.aisles.values():
        points = np.array([scale.display(point) for point in aisle.polygon], dtype=np.int32)
        color = SELECTED if aisle.id == editor.selected else AISLE
        cv2.polylines(view, [points], True, color, 2, cv2.LINE_AA)
        x, y = scale.display(aisle.polygon[0])
        cv2.putText(view, aisle.id, (x + 5, max(15, y - 5)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, color, 2, cv2.LINE_AA)
    if editor.entrance is not None:
        a, b = (scale.display(point) for point in editor.entrance.line)
        mid = ((a[0] + b[0]) // 2, (a[1] + b[1]) // 2)
        cv2.line(view, a, b, ENTRANCE, 2, cv2.LINE_AA)
        cv2.arrowedLine(view, mid, scale.display(editor.entrance.inside),
                        ENTRANCE, 2, cv2.LINE_AA, tipLength=0.12)
    if editor.vertices:
        points = np.array([scale.display(point) for point in editor.vertices], dtype=np.int32)
        cv2.polylines(view, [points], False, DRAFT, 2, cv2.LINE_AA)
        for point in editor.vertices:
            cv2.circle(view, scale.display(point), 4, DRAFT, -1, cv2.LINE_AA)

    shortcuts = ("E Entrance   A Add aisle   R Redraw selected   D Remove   S Save   Q Quit",
                 "Click to select or draw   Enter Finish aisle   Backspace Undo   Esc Cancel")
    for row, label in enumerate((*shortcuts, editor.notice)):
        cv2.putText(view, label, (14, scale.height + 25 + 28 * row),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.56, (235, 237, 240), 1, cv2.LINE_AA)
    return view


def _read_frame(path: Path, seconds: float) -> np.ndarray:
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("--at-seconds must be a finite non-negative number")
    info = read_clip_info(path)
    if not math.isfinite(info.fps) or info.fps <= 0:
        raise ValueError(f"invalid frame rate for {path}")
    check_intervals(info, [(seconds, None)])
    segment = open_segment(path, seconds)
    try:
        return next(segment)
    except StopIteration:
        raise ValueError(f"no frame to read at {seconds:g} seconds in {path}") from None
    finally:
        segment.close()


def _window_visible() -> bool:
    try:
        return cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) >= 1
    except cv2.error:
        return False


def _edit(path: Path, frame: np.ndarray) -> None:
    entrance, areas = load_site_geometry(path)
    editor = Editor(entrance, {area.id: area for area in areas})
    height, width = frame.shape[:2]
    scale = PreviewScale.fit(width, height)

    def on_mouse(event, x, y, _flags, _user_data):
        if event == cv2.EVENT_LBUTTONDOWN:
            point = scale.original(x, y)
            if point is not None:
                try:
                    editor.click(point)
                except ValueError as error:
                    editor.notice = str(error)

    cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(WINDOW, on_mouse)
    try:
        while True:
            cv2.imshow(WINDOW, _draw(frame, scale, editor))
            key = cv2.waitKey(40) & 0xFF
            if key in (ord("q"), ord("Q")) or not _window_visible():
                return
            try:
                if key == 27:
                    if editor.mode is None:
                        return
                    editor.cancel()
                elif editor.mode is not None:
                    if key in (8, 127):
                        editor.undo()
                    elif key in (10, 13) and editor.mode == "aisle":
                        if not is_simple_polygon(editor.vertices):
                            raise ValueError("Draw at least three vertices without crossing edges.")
                        aisle_id = editor.redraw_id
                        if aisle_id is None:
                            editor.notice = "Type the aisle ID in the terminal and press Enter."
                            cv2.imshow(WINDOW, _draw(frame, scale, editor))
                            cv2.waitKey(1)
                            aisle_id = input("Aisle ID: ").strip()
                        editor.finish_aisle(aisle_id)
                elif key in (ord("e"), ord("E")):
                    editor.begin("entrance")
                elif key in (ord("a"), ord("A")):
                    editor.begin("aisle")
                elif key in (ord("r"), ord("R")) and editor.selected is not None:
                    editor.begin("aisle", editor.selected)
                elif key in (ord("d"), ord("D")):
                    editor.delete_selected()
                elif key in (ord("s"), ord("S")):
                    if editor.entrance is None:
                        raise ValueError("Draw the entrance line first.")
                    save_site_geometry(path, editor.entrance, tuple(editor.aisles.values()))
                    editor.notice = "Configuration saved."
                    print(f"Saved {path}")
            except (EOFError, OSError, ValueError) as error:
                editor.notice = str(error) or "Aisle ID input closed. Press Esc to cancel."
    finally:
        if _window_visible():
            cv2.destroyWindow(WINDOW)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m setup_tool.draw_areas", description=__doc__)
    parser.add_argument("--config", required=True, type=Path, help="existing edge TOML to edit")
    parser.add_argument("--input", required=True, type=Path, help="recorded video file")
    parser.add_argument("--at-seconds", type=float, default=0.0, help="choose the preview frame")
    args = parser.parse_args(argv)
    try:
        frame = _read_frame(args.input, args.at_seconds)
        _edit(args.config, frame)
    except (OSError, ValueError, cv2.error) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
