"""Write a stabilized copy of a shaky recording to a new video file (ODK-69).

Test-data workaround for the mock-store recording, whose camera moved during the
session: every frame is aligned to the frame at --reference-seconds, with the same
alignment as tools/stabilized.py (ORB features and a RANSAC homography), and written
to a new file. The edge can then read the copy directly, without stabilized.py.

The copy keeps the frame count, the frame rate and the size of the original, so the
times in ground-truth/ stay valid. It is written with OpenCV's "mp4v" codec. The
script writes the output video only, no single frame or image. Keep the copy outside
every repository, like the original.

Run from the odak-edge repository root, for example:
  python tools\\write_stabilized.py --input ..\\data\\clips\\mockstore_s5_20261202.mp4 --output ..\\data\\clips\\mockstore_s5_20261202_stabilized.mp4
"""
import argparse
import sys
from pathlib import Path

import cv2

from stabilized import REFERENCE_SECONDS, _Stabilizer

FOURCC = "mp4v"


def _properties(video: cv2.VideoCapture) -> tuple[int, float, tuple[int, int]]:
    """Frame count, frame rate and (width, height) as the container reports them."""
    return (int(video.get(cv2.CAP_PROP_FRAME_COUNT)), video.get(cv2.CAP_PROP_FPS),
            (int(video.get(cv2.CAP_PROP_FRAME_WIDTH)), int(video.get(cv2.CAP_PROP_FRAME_HEIGHT))))


def write_stabilized(source: Path, target: Path, *, overwrite: bool = False) -> _Stabilizer:
    """Align every frame of source to its reference frame and write them to target."""
    if not source.is_file():
        raise FileNotFoundError(f"video not found: {source}")
    if target.resolve() == source.resolve():
        raise ValueError("--output must not be the input file")
    if target.is_dir():
        raise ValueError(f"--output is a folder, give a file name: {target}")
    if target.exists() and not overwrite:
        raise ValueError(f"{target} already exists; pass --overwrite to replace it")
    if not target.parent.is_dir():
        raise FileNotFoundError(f"output folder not found: {target.parent}")

    video = cv2.VideoCapture(str(source))
    try:
        count, fps, size = _properties(video)
        if not video.isOpened() or not fps > 0:
            raise ValueError(f"cannot open video: {source}")
        reference_frame = round(REFERENCE_SECONDS * fps)
        video.set(cv2.CAP_PROP_POS_FRAMES, reference_frame)
        ok, reference = video.read()
        if not ok:
            raise ValueError(f"cannot read the reference frame at {REFERENCE_SECONDS}s of {source}")
        stabilize = _Stabilizer(reference)
        video.set(cv2.CAP_PROP_POS_FRAMES, 0)

        writer = cv2.VideoWriter(str(target), cv2.VideoWriter_fourcc(*FOURCC), fps, size)
        if not writer.isOpened():
            raise RuntimeError(f"cannot write video: {target}")
        try:
            while True:
                ok, frame = video.read()
                if not ok:
                    break
                writer.write(stabilize(frame))
        finally:
            writer.release()
    finally:
        video.release()

    check = cv2.VideoCapture(str(target))
    try:
        written = _properties(check)
    finally:
        check.release()
    expected = (count, fps, size)
    if stabilize.frames != count or written[0] != count or written[2] != size \
            or abs(written[1] - fps) > 1e-3:
        raise RuntimeError(f"copy does not match the original: read {stabilize.frames} frames, "
                           f"original (frames, fps, size) {expected}, copy {written}")
    return stabilize


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python tools/write_stabilized.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--input", required=True, type=Path, help="shaky video file to read")
    p.add_argument("--output", required=True, type=Path, help="new video file to write")
    p.add_argument("--overwrite", action="store_true", help="replace --output if it exists")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        s = write_stabilized(args.input, args.output, overwrite=args.overwrite)
    except (ValueError, FileNotFoundError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"stabilized {s.frames} frames, {s.fallbacks} without a match", file=sys.stderr)
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
