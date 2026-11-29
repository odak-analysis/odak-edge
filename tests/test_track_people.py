"""Running detection and tracking on a clip with the debug view."""
from pathlib import Path

import pytest

from analysis import track_people
from analysis.pipeline import EdgePipeline, load_pipeline_config
from analysis.track_people import main
from tests.fakes import FakeSession

EXAMPLE = str(Path(__file__).resolve().parents[1] / "config" / "edge.example.toml")


@pytest.fixture
def screen(monkeypatch):
    """Fake window: records shown frames; ``keys`` maps a frame number to a key press."""
    state = {"shown": 0, "keys": {}, "runtime": None}

    def imshow(_title, _image):
        state["shown"] += 1

    def wait_key(_delay):
        return state["keys"].get(state["shown"], -1)

    def fake_open(_config, runtime):
        state["runtime"] = runtime
        return EdgePipeline(FakeSession([(50, 0.9), (300, 0.9)]), load_pipeline_config(EXAMPLE))

    monkeypatch.setattr(track_people.cv2, "imshow", imshow)
    monkeypatch.setattr(track_people.cv2, "waitKey", wait_key)
    monkeypatch.setattr(track_people.cv2, "destroyAllWindows", lambda: None)
    monkeypatch.setattr(track_people, "open_pipeline", fake_open)
    return state


def test_runs_the_whole_clip_and_shows_every_frame(tiny_clip, screen, capsys):
    assert main(["--config", EXAMPLE, "--input", str(tiny_clip)]) == 0
    assert screen["shown"] == 50
    assert capsys.readouterr().out.strip() == "50 frames processed"


def test_console_output_contains_no_track_numbers(tiny_clip, screen, capsys):
    main(["--config", EXAMPLE, "--input", str(tiny_clip)])
    out = capsys.readouterr()
    assert out.out == "50 frames processed\n" and out.err == ""


def test_runtime_defaults_to_cpu_and_gpu_can_be_chosen(tiny_clip, screen):
    main(["--config", EXAMPLE, "--input", str(tiny_clip)])
    assert screen["runtime"] == "cpu"
    main(["--config", EXAMPLE, "--input", str(tiny_clip), "--runtime", "gpu"])
    assert screen["runtime"] == "gpu"


def test_start_seconds_skips_the_beginning(tiny_clip, screen, capsys):
    main(["--config", EXAMPLE, "--input", str(tiny_clip), "--start-seconds", "2"])
    assert capsys.readouterr().out.strip() == "30 frames processed"


def test_start_seconds_past_the_end_returns_2(tiny_clip, screen, capsys):
    assert main(["--config", EXAMPLE, "--input", str(tiny_clip), "--start-seconds", "100"]) == 2
    out = capsys.readouterr()
    assert out.err.startswith("error: no frame to read") and out.out == ""


def test_writes_nothing_to_disk(tiny_clip, tmp_path, screen, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    main(["--config", EXAMPLE, "--input", str(tiny_clip)])
    assert list(work.iterdir()) == []


def test_q_stops_early(tiny_clip, screen, capsys):
    screen["keys"][3] = ord("q")
    main(["--config", EXAMPLE, "--input", str(tiny_clip)])
    assert capsys.readouterr().out.strip() == "3 frames processed"


def test_missing_input_returns_2(tmp_path, screen, capsys):
    assert main(["--config", EXAMPLE, "--input", str(tmp_path / "nope.mp4")]) == 2
    assert "nope.mp4" in capsys.readouterr().err


def test_gpu_unavailable_returns_2_with_message(tiny_clip, screen, monkeypatch, capsys):
    def no_gpu(_config, _runtime):
        raise RuntimeError("GPU requested but ONNX Runtime has no CUDA provider")
    monkeypatch.setattr(track_people, "open_pipeline", no_gpu)
    assert main(["--config", EXAMPLE, "--input", str(tiny_clip), "--runtime", "gpu"]) == 2
    assert capsys.readouterr().err.startswith("error: GPU requested")
