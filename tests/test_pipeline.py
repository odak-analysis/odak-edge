"""Detection (ODK-42) followed by tracking (ODK-44), on CPU or GPU."""
from pathlib import Path

import numpy as np
import pytest

from analysis import pipeline
from analysis.pipeline import (EdgePipeline, PipelineConfig, load_pipeline_config,
                               open_pipeline, open_session, processed_size)
from analysis.tracking import TrackerConfig
from tests.fakes import FakeSession

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "config" / "edge.example.toml"
MODEL = (REPO / "config" / "../../models/rtmo-s/end2end.onnx").resolve()
FRAME = np.zeros((1080, 1920, 3), np.uint8)


def config(**tracker):
    return PipelineConfig(Path("m.onnx"), (640, 640), 0.5, TrackerConfig(det_thresh=0.45, **tracker))


def run(session, cfg, frames):
    with EdgePipeline(session, cfg) as p:
        return [p.process(FRAME) for _ in range(frames)]


def test_two_walking_people_keep_distinct_stable_track_ids():
    out = run(FakeSession([(50, 0.9), (300, 0.9)]), config(), 10)
    ids_at_5 = sorted(t.track_id for t in out[4])
    assert len(set(ids_at_5)) == 2
    assert sorted(t.track_id for t in out[9]) == ids_at_5
    assert all(t.keypoints.shape == (17, 3) for t in out[9])


def test_boxes_are_in_source_frame_pixels():
    out = run(FakeSession([(50, 0.9)]), config(), 5)
    x1, y1, x2, y2 = out[4][0].box
    assert (x2 - x1, y2 - y1) == pytest.approx((120, 360), abs=1)  # 40 x 120 model px, scale 3


def test_person_scoring_055_gets_a_track_with_the_example_config():
    out = run(FakeSession([(50, 0.55)]), load_pipeline_config(EXAMPLE), 5)
    assert len(out[4]) == 1


def test_config_rejects_det_thresh_not_below_box_score():
    with pytest.raises(ValueError, match="det_thresh"):
        PipelineConfig(Path("m.onnx"), (640, 640), 0.5, TrackerConfig(det_thresh=0.6))


def test_empty_frames_still_count_for_the_tracker():
    # max_age 2: the track is dropped only if the 5 empty frames reach the tracker
    out = run(FakeSession([(50, 0.9)], absent=range(5, 10)), config(max_age=2, min_hits=1), 13)
    assert out[5] == []
    assert out[12][0].track_id != out[4][0].track_id


def test_processed_size_matches_detect_resizing():
    assert processed_size(1920, 1080, (640, 640)) == (640, 360)
    assert processed_size(1920, 1080, (320, 320)) == (320, 180)


def test_example_config_resolves_model_path_from_any_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cfg = load_pipeline_config(EXAMPLE)
    assert cfg.model_path == MODEL
    assert (cfg.frame_size, cfg.box_score, cfg.tracker.det_thresh) == ((640, 640), 0.5, 0.45)


def test_unknown_detector_setting_raises(tmp_path):
    path = tmp_path / "edge.toml"
    path.write_text('[detector]\nmodel_path = "m.onnx"\nthreshold = 0.3\n', encoding="utf-8")
    with pytest.raises(ValueError, match="threshold"):
        load_pipeline_config(path)


def test_unknown_runtime_raises(tmp_path):
    with pytest.raises(ValueError, match="tpu"):
        open_session(tmp_path / "m.onnx", "tpu")


def test_missing_model_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        open_session(tmp_path / "nope.onnx", "cpu")


class RecordingSession:
    def __init__(self, path, providers):
        self.asked = providers

    def get_providers(self):
        return self.runs_on

    runs_on = ["CPUExecutionProvider"]


@pytest.fixture
def model_file(tmp_path):
    path = tmp_path / "m.onnx"
    path.touch()
    return path


def test_cpu_runtime_asks_only_for_the_cpu_provider(model_file, monkeypatch):
    monkeypatch.setattr(pipeline.ort, "InferenceSession", RecordingSession)
    assert open_session(model_file, "cpu").asked == ["CPUExecutionProvider"]


def test_gpu_without_cuda_provider_raises(model_file, monkeypatch):
    monkeypatch.setattr(pipeline.ort, "preload_dlls", lambda: None, raising=False)
    monkeypatch.setattr(pipeline.ort, "get_available_providers", lambda: ["CPUExecutionProvider"])
    monkeypatch.setattr(pipeline.ort, "InferenceSession", RecordingSession)
    with pytest.raises(RuntimeError, match="CUDA"):
        open_session(model_file, "gpu")


def test_gpu_session_that_runs_on_cpu_is_rejected(model_file, monkeypatch):
    monkeypatch.setattr(pipeline.ort, "preload_dlls", lambda: None, raising=False)
    monkeypatch.setattr(pipeline.ort, "get_available_providers",
                        lambda: ["CUDAExecutionProvider", "CPUExecutionProvider"])
    monkeypatch.setattr(pipeline.ort, "InferenceSession", RecordingSession)
    with pytest.raises(RuntimeError, match="CPUExecutionProvider"):
        open_session(model_file, "gpu")


def test_gpu_session_on_cuda_is_accepted(model_file, monkeypatch):
    class CudaSession(RecordingSession):
        runs_on = ["CUDAExecutionProvider", "CPUExecutionProvider"]
    monkeypatch.setattr(pipeline.ort, "preload_dlls", lambda: None, raising=False)
    monkeypatch.setattr(pipeline.ort, "get_available_providers",
                        lambda: ["CUDAExecutionProvider", "CPUExecutionProvider"])
    monkeypatch.setattr(pipeline.ort, "InferenceSession", CudaSession)
    assert open_session(model_file, "gpu").asked == ["CUDAExecutionProvider"]


def test_pipeline_reports_models_and_runtime():
    with EdgePipeline(FakeSession([], providers=["CUDAExecutionProvider"]), config()) as p:
        assert p.models == ("m.onnx", "OC-SORT") and p.runtime == "CUDAExecutionProvider"


def test_pipeline_writes_nothing_to_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    run(FakeSession([(50, 0.9)]), config(), 10)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.skipif(not MODEL.exists(), reason="model weights are kept outside the repository")
def test_real_model_on_cpu_finds_nobody_on_a_black_frame():
    with open_pipeline(EXAMPLE, "cpu") as p:
        assert p.runtime == "CPUExecutionProvider"
        assert p.process(FRAME) == []
