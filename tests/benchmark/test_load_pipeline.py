"""The speed run measures the real edge pipeline (ODK-42 detection and ODK-44 tracking)."""
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pytest

from analysis.benchmark import pipeline as bench
from analysis.benchmark.pipeline import PipelineInfo, load_pipeline
from analysis.pipeline import EdgePipeline, load_pipeline_config
from tests.fakes import FakeSession

REPO = Path(__file__).resolve().parents[2]
EXAMPLE = REPO / "config" / "edge.example.toml"
MODEL = load_pipeline_config(EXAMPLE).model_path
FRAME = np.zeros((1080, 1920, 3), np.uint8)


@pytest.fixture
def fake_edge(monkeypatch):
    session = FakeSession([(50, 0.9)])
    monkeypatch.setattr(bench, "open_pipeline",
                        lambda config, runtime: EdgePipeline(session, load_pipeline_config(config)))
    return session


def test_info_reports_models_runtime_and_processed_size(fake_edge):
    p = load_pipeline(EXAMPLE, "cpu", 1920, 1080)
    try:
        assert p.info == PipelineInfo(("end2end.onnx", "OC-SORT"), "CPUExecutionProvider", (640, 360))
    finally:
        p.close()


def test_process_runs_detection_and_tracking_and_keeps_nothing(fake_edge):
    p = load_pipeline(EXAMPLE, "cpu", 1920, 1080)
    try:
        assert [p.process(FRAME) for _ in range(3)] == [None, None, None]
        assert fake_edge.frame == 3
    finally:
        p.close()


@pytest.mark.skipif(not MODEL.exists(), reason="model weights are kept outside the repository")
def test_real_model_loads_on_cpu():
    p = load_pipeline(EXAMPLE, "cpu", 1920, 1080)
    try:
        assert p.info.runtime == "CPUExecutionProvider"
        p.process(FRAME)
    finally:
        p.close()


@pytest.mark.skipif(not MODEL.exists() or "CUDAExecutionProvider" not in ort.get_available_providers(),
                    reason="needs the model weights and a CUDA build of ONNX Runtime")
def test_real_model_loads_on_gpu():
    p = load_pipeline(EXAMPLE, "gpu", 1920, 1080)
    try:
        assert p.info.runtime == "CUDAExecutionProvider"
        p.process(FRAME)
    finally:
        p.close()
