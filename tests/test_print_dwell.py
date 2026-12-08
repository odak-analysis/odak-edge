import pytest

from analysis import print_dwell
from analysis.tracking import TrackedPerson

SITE = """[store]
id = "store-01"
[entrance]
line = [[0, 24], [64, 24]]
inside = [32, 40]
[dwell]
visit_gap_seconds = 0.2
[[aisles]]
id = "test-aisle"
polygon = [[10, 25], [55, 25], [55, 45], [10, 45]]
"""


class FakePipeline:
    """Two visits: one ends mid-segment, and one stays open."""

    def __init__(self):
        self.frame = 0

    def process(self, frame):
        y = 40 if self.frame in (1, 2) or self.frame >= 7 else 10
        self.frame += 1
        return [TrackedPerson(4242, (22, y - 8, 42, y), score=0.9, keypoints=None)]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(print_dwell, "open_pipeline", lambda config, runtime: FakePipeline())
    path = tmp_path / "edge.toml"
    path.write_text(SITE, encoding="utf-8")
    return path


def test_clip_command_uses_video_times_and_flushes_at_end(site, tiny_clip, capsys, monkeypatch):
    monkeypatch.chdir(site.parent)
    before = sorted(site.parent.rglob("*"))
    assert print_dwell.main([
        "--config", str(site), "--input", str(tiny_clip),
        "--start-seconds", "1", "--end-seconds", "2",
    ]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "aisle test-aisle ended at 1.300 s, duration 0.200 s",
        "aisle test-aisle ended at 1.900 s, duration 0.200 s",
        "2 aisle visits in 10 frames",
    ]
    assert sorted(site.parent.rglob("*")) == before


def test_interrupt_closes_at_the_last_processed_frame(site, tiny_clip, capsys, monkeypatch):
    class InterruptedPipeline(FakePipeline):
        def process(self, frame):
            if self.frame == 3:
                raise KeyboardInterrupt
            return super().process(frame)

    monkeypatch.setattr(print_dwell, "open_pipeline", lambda config, runtime: InterruptedPipeline())
    assert print_dwell.main(["--config", str(site), "--input", str(tiny_clip)]) == 130
    assert capsys.readouterr().out.splitlines() == [
        "aisle test-aisle ended at 0.200 s, duration 0.100 s",
        "1 aisle visits in 3 frames",
    ]


def test_closing_preview_flushes_visits_and_releases_window(site, tiny_clip, capsys, monkeypatch):
    class Preview:
        frames = 0
        closed = False

        def show(self, view):
            self.frames += 1
            return self.frames < 3

        def close(self):
            self.closed = True

    preview = Preview()
    monkeypatch.setattr(print_dwell, "_Preview", lambda fps: preview)
    assert print_dwell.main(["--config", str(site), "--input", str(tiny_clip), "--show"]) == 0
    assert preview.closed
    assert capsys.readouterr().out.splitlines() == [
        "aisle test-aisle ended at 0.200 s, duration 0.100 s",
        "1 aisle visits in 3 frames",
    ]


@pytest.mark.parametrize("option", ["--start-seconds", "--end-seconds"])
@pytest.mark.parametrize("value", ["inf", "-inf", "nan"])
def test_clip_command_rejects_nonfinite_times(site, tiny_clip, capsys, option, value):
    assert print_dwell.main([
        "--config", str(site), "--input", str(tiny_clip), f"{option}={value}",
    ]) == 2
    assert "video times must be finite" in capsys.readouterr().err


def test_clip_command_reports_a_missing_aisle(site, tiny_clip, capsys):
    site.write_text(SITE.split("[dwell]")[0], encoding="utf-8")
    assert print_dwell.main(["--config", str(site), "--input", str(tiny_clip)]) == 2
    assert "configure at least one [[aisles]] area" in capsys.readouterr().err
