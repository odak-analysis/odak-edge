"""ODK-69: tools/write_stabilized.py writes an aligned copy with the original's timing."""
from pathlib import Path

import cv2
import numpy as np
import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"

FPS = 10.0
SIZE = (320, 240)          # (width, height)
FRAMES = 110               # 11 s, so the reference frame at 10 s (frame 100) exists
SHIFT = 12                 # pixels the "camera" moves to the right in frames 0-49


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    import write_stabilized
    return write_stabilized


def _scene():
    """A fixed random texture with enough corners for ORB, a bit larger than the frame."""
    rng = np.random.default_rng(69)
    blocks = rng.integers(0, 256, (SIZE[1] // 8 + 4, SIZE[0] // 8 + 4), np.uint8)
    grey = cv2.resize(blocks, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
    return cv2.cvtColor(grey, cv2.COLOR_GRAY2BGR)


def _view(scene, shift):
    """The frame a camera sees when it has moved `shift` pixels to the right."""
    return np.ascontiguousarray(scene[16:16 + SIZE[1], 16 + shift:16 + shift + SIZE[0]])


@pytest.fixture
def shaky_clip(tmp_path):
    scene = _scene()
    path = tmp_path / "shaky.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), FPS, SIZE)
    for i in range(FRAMES):
        writer.write(_view(scene, SHIFT if i < 50 else 0))
    writer.release()
    return path


def _frame(path, index):
    video = cv2.VideoCapture(str(path))
    video.set(cv2.CAP_PROP_POS_FRAMES, index)
    ok, frame = video.read()
    video.release()
    assert ok
    return frame.astype(np.int16)


def _difference(a, b):
    """Mean absolute difference in the middle of the frame (warped borders are black)."""
    return float(np.abs(a - b)[40:-40, 40:-40].mean())


def test_copy_keeps_frame_count_rate_and_size(tool, shaky_clip, tmp_path):
    out = tmp_path / "stable.mp4"
    assert tool.main(["--input", str(shaky_clip), "--output", str(out)]) == 0
    video = cv2.VideoCapture(str(out))
    assert int(video.get(cv2.CAP_PROP_FRAME_COUNT)) == FRAMES
    assert video.get(cv2.CAP_PROP_FPS) == pytest.approx(FPS)
    assert (int(video.get(cv2.CAP_PROP_FRAME_WIDTH)), int(video.get(cv2.CAP_PROP_FRAME_HEIGHT))) == SIZE
    video.release()


def test_moved_frames_are_aligned_to_the_reference(tool, shaky_clip, tmp_path):
    out = tmp_path / "stable.mp4"
    stabilizer = tool.write_stabilized(shaky_clip, out)
    assert stabilizer.fallbacks == 0
    reference = _frame(shaky_clip, 100)
    before = _difference(_frame(shaky_clip, 10), reference)
    after = _difference(_frame(out, 10), reference)
    assert after < before / 3


def test_refuses_to_write_over_the_input(tool, shaky_clip, capsys):
    assert tool.main(["--input", str(shaky_clip), "--output", str(shaky_clip)]) == 2
    assert "must not be the input" in capsys.readouterr().err


def test_keeps_an_existing_output_unless_asked(tool, shaky_clip, tmp_path, capsys):
    out = tmp_path / "stable.mp4"
    out.write_bytes(b"keep me")
    assert tool.main(["--input", str(shaky_clip), "--output", str(out)]) == 2
    assert "--overwrite" in capsys.readouterr().err
    assert out.read_bytes() == b"keep me"
    assert tool.main(["--input", str(shaky_clip), "--output", str(out), "--overwrite"]) == 0


def test_clip_shorter_than_the_reference_time_is_an_error(tool, tiny_clip, tmp_path, capsys):
    assert tool.main(["--input", str(tiny_clip), "--output", str(tmp_path / "out.mp4")]) == 2
    assert "reference frame" in capsys.readouterr().err


def test_missing_input_or_output_folder_is_an_error(tool, shaky_clip, tmp_path, capsys):
    assert tool.main(["--input", str(tmp_path / "none.mp4"), "--output", str(tmp_path / "o.mp4")]) == 2
    assert tool.main(["--input", str(shaky_clip), "--output", str(tmp_path / "no" / "o.mp4")]) == 2
    assert tool.main(["--input", str(shaky_clip), "--output", str(tmp_path), "--overwrite"]) == 2
    err = capsys.readouterr().err
    assert "video not found" in err and "output folder not found" in err and "is a folder" in err


def test_writes_no_file_besides_the_output(tool, shaky_clip, tmp_path):
    out = tmp_path / "stable.mp4"
    tool.write_stabilized(shaky_clip, out)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["shaky.avi", "stable.mp4"]
