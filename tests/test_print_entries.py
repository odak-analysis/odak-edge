from types import SimpleNamespace

import pytest

from analysis import print_entries
from analysis.tracking import TrackedPerson, TrackerConfig

SITE = '''[store]
id = "store-01"
[entrance]
line = [[0, 24], [64, 24]]
inside = [32, 40]
dead_band = 2
'''


class FakePipeline:
    """One person who is outside on frames 0-2 and inside from frame 3 on."""

    def __init__(self):
        self.config = SimpleNamespace(tracker=TrackerConfig())
        self.frame = 0

    def process(self, frame):
        foot = 10 if self.frame < 3 else 40
        self.frame += 1
        return [TrackedPerson(track_id=4242, box=(22, foot - 8, 42, foot), score=0.9, keypoints=None)]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(print_entries, "open_pipeline", lambda config, runtime: FakePipeline())
    path = tmp_path / "edge.toml"
    path.write_text(SITE, encoding="utf-8")
    return path


def args(site, clip, *extra):
    return ["--config", str(site), "--input", str(clip), *extra]


def test_prints_entries_and_summary(site, tiny_clip, capsys):
    assert print_entries.main(args(site, tiny_clip)) == 0
    assert capsys.readouterr().out.splitlines() == ["entry at 00:00.3", "1 entries in 50 frames"]


def test_times_are_video_times_after_a_start(site, tiny_clip, capsys):
    assert print_entries.main(args(site, tiny_clip, "--start-seconds", "1", "--end-seconds", "3")) == 0
    assert capsys.readouterr().out.splitlines() == ["entry at 00:01.3", "1 entries in 20 frames"]


def test_output_has_no_track_number(site, tiny_clip, capsys):
    print_entries.main(args(site, tiny_clip))
    assert "4242" not in "".join(capsys.readouterr())


def test_writes_no_file(site, tiny_clip, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    before = sorted(tmp_path.rglob("*"))
    assert print_entries.main(args(site, tiny_clip)) == 0
    assert sorted(tmp_path.rglob("*")) == before


@pytest.mark.parametrize("extra", [
    ("--start-seconds", "2", "--end-seconds", "1"),
    ("--start-seconds", "-1"),
    ("--start-seconds", "100"),
])
def test_bad_interval_is_an_error(site, tiny_clip, capsys, extra):
    assert print_entries.main(args(site, tiny_clip, *extra)) == 2
    assert "error:" in capsys.readouterr().err


@pytest.mark.parametrize("seconds, text", [(0.3, "00:00.3"), (59.96, "01:00.0"), (402.0, "06:42.0")])
def test_video_time_text(seconds, text):
    assert print_entries.video_time(seconds) == text
