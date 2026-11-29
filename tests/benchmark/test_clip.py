import pytest

from analysis.benchmark import clip
from analysis.benchmark.clip import check_intervals, open_segment, read_clip_info


def test_clip_info_reads_size_fps_and_frame_count(tiny_clip):
    i = read_clip_info(tiny_clip)
    assert (i.width, i.height, i.fps, i.frame_count) == (64, 48, 10.0, 50)


def test_whole_clip_by_default(tiny_clip):
    assert sum(1 for _ in open_segment(tiny_clip)) == 50


def test_open_segment_reads_only_frames_in_range(tiny_clip):
    frames = list(open_segment(tiny_clip, 2.0, 3.0))
    assert len(frames) == 10
    assert abs(float(frames[0].mean()) - 100) <= 3  # frame 20 -> 20 * 5, MJPG is lossy


def test_open_segment_opens_and_seeks_before_the_first_read(tiny_clip, monkeypatch):
    calls = []
    real = clip.cv2.VideoCapture

    class Spy:
        def __init__(self, path):
            self.cap = real(path)
            calls.append("open")

        def set(self, prop, value):
            calls.append("seek")
            return self.cap.set(prop, value)

        def __getattr__(self, name):
            return getattr(self.cap, name)

    monkeypatch.setattr(clip.cv2, "VideoCapture", Spy)
    reader = open_segment(tiny_clip, 2.0, 3.0)
    assert calls[-2:] == ["open", "seek"]
    reader.close()


def test_closed_segment_gives_no_more_frames(tiny_clip):
    reader = open_segment(tiny_clip)
    next(reader)
    reader.close()
    assert list(reader) == []


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        read_clip_info(tmp_path / "missing.mp4")
    with pytest.raises(FileNotFoundError):
        open_segment(tmp_path / "missing.mp4")


@pytest.mark.parametrize("start, end", [(6.0, None), (3.0, 2.0), (-1.0, 2.0)])
def test_segment_outside_clip_raises(tiny_clip, start, end):
    with pytest.raises(ValueError):
        check_intervals(read_clip_info(tiny_clip), [(start, end)])


def test_segment_end_beyond_clip_raises(tiny_clip):
    info = read_clip_info(tiny_clip)
    check_intervals(info, [(0.0, 5.0)])  # the whole 5 s clip is fine
    with pytest.raises(ValueError, match="7.99"):
        check_intervals(info, [(0.0, 1.0), (2.0, 7.99)])
