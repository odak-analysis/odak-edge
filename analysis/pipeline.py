"""The edge pipeline: person detection (ODK-42) followed by tracking (ODK-44).

Frames are processed in memory only. The detector runs on ONNX Runtime with the
CPU or, when asked for, the CUDA (GPU) provider; a GPU request that ends up on the
CPU is an error, so a run never reports the wrong hardware.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import onnxruntime as ort

from .detect_people import detect
from .tracking import Detection, PersonTracker, TrackedPerson, TrackerConfig

RUNTIMES = ("cpu", "gpu")
CPU_PROVIDER = "CPUExecutionProvider"
CUDA_PROVIDER = "CUDAExecutionProvider"
_DETECTOR_KEYS = frozenset({"model_path", "frame_size", "box_score"})


@dataclass(frozen=True)
class PipelineConfig:
    model_path: Path
    frame_size: tuple[int, int] = (640, 640)
    box_score: float = 0.5
    tracker: TrackerConfig = field(default_factory=TrackerConfig)

    def __post_init__(self) -> None:
        if len(self.frame_size) != 2 or any(not 1 <= side <= 640 for side in self.frame_size):
            raise ValueError(f"frame_size must be two sides between 1 and 640, got {self.frame_size}")
        if not 0 <= self.box_score <= 1:
            raise ValueError(f"box_score must be in [0, 1], got {self.box_score}")
        if self.tracker.det_thresh >= self.box_score:
            raise ValueError(
                f"tracker det_thresh ({self.tracker.det_thresh}) must be below detector "
                f"box_score ({self.box_score}), so every detected person can get a track number"
            )


def load_pipeline_config(path: Path) -> PipelineConfig:
    """Read [detector] and [tracker]; a relative model path is taken from the file's folder."""
    path = Path(path)
    with open(path, "rb") as f:
        data: dict[str, Any] = tomllib.load(f)
    detector = dict(data.get("detector", {}))
    unknown = sorted(set(detector) - _DETECTOR_KEYS)
    if unknown:
        raise ValueError(f"unknown detector setting(s): {', '.join(unknown)}")
    if "model_path" not in detector:
        raise ValueError("detector model_path is missing")
    model_path = (path.parent / detector.pop("model_path")).resolve()
    if "frame_size" in detector:
        detector["frame_size"] = tuple(detector["frame_size"])
    return PipelineConfig(model_path=model_path,
                          tracker=TrackerConfig.from_mapping(data.get("tracker", {})),
                          **detector)


def open_session(model_path: Path, runtime: str) -> ort.InferenceSession:
    """Open the detector on the CPU or on the GPU (CUDA)."""
    if runtime not in RUNTIMES:
        raise ValueError(f"runtime must be one of {RUNTIMES}, got {runtime!r}")
    model_path = Path(model_path)
    if not model_path.is_file():
        raise FileNotFoundError(f"model file not found: {model_path}")
    if runtime == "cpu":
        return ort.InferenceSession(str(model_path), providers=[CPU_PROVIDER])

    ort.preload_dlls()  # CUDA and cuDNN DLLs installed with pip
    if CUDA_PROVIDER not in ort.get_available_providers():
        raise RuntimeError("GPU requested but ONNX Runtime has no CUDA provider "
                           f"(available: {ort.get_available_providers()})")
    session = ort.InferenceSession(str(model_path), providers=[CUDA_PROVIDER])
    if session.get_providers()[0] != CUDA_PROVIDER:
        raise RuntimeError(f"GPU requested but the detector runs on {session.get_providers()[0]}")
    return session


def to_detections(raw: Sequence) -> list[Detection]:
    """Turn the (box, score, keypoints) tuples of ``detect`` into tracker input."""
    return [Detection(box=tuple(float(v) for v in box), score=float(score),
                      keypoints=np.asarray(points, dtype=np.float32))
            for box, score, points in raw]


def processed_size(width: int, height: int, frame_size: tuple[int, int]) -> tuple[int, int]:
    """Size of the image inside the model input, computed the same way as ``detect``."""
    scale = min(frame_size[0] / width, frame_size[1] / height)
    return max(1, round(width * scale)), max(1, round(height * scale))


class EdgePipeline:
    """Detection then tracking, one frame at a time. Track numbers stay in memory."""

    def __init__(self, session, config: PipelineConfig) -> None:
        self.config = config
        self._session = session
        self._input_name = session.get_inputs()[0].name
        self.runtime: str = session.get_providers()[0]
        self.models: tuple[str, str] = (Path(config.model_path).name, "OC-SORT")
        self._tracker = PersonTracker(config.tracker)

    def process(self, frame: np.ndarray) -> list[TrackedPerson]:
        raw = detect(frame, self._session, self._input_name, self.config.box_score,
                     frame_size=self.config.frame_size)
        return self._tracker.update(to_detections(raw))  # also on frames without people

    def close(self) -> None:
        self._tracker.close()

    def __enter__(self) -> "EdgePipeline":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def open_pipeline(config_path: Path, runtime: str) -> EdgePipeline:
    config = load_pipeline_config(config_path)
    return EdgePipeline(open_session(config.model_path, runtime), config)
