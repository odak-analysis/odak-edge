"""What the benchmark needs from a pipeline: a name for the conditions and a per-frame call."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from ..pipeline import EdgePipeline, open_pipeline, processed_size


@dataclass(frozen=True)
class PipelineInfo:
    models: tuple[str, ...]
    runtime: str
    processed_size: tuple[int, int]


class FramePipeline(Protocol):
    info: PipelineInfo

    def process(self, frame: np.ndarray) -> None: ...

    def close(self) -> None: ...


class MeasuredPipeline:
    """The edge pipeline as the benchmark sees it: the per-frame result is dropped."""

    def __init__(self, edge: EdgePipeline, info: PipelineInfo) -> None:
        self._edge = edge
        self.info = info

    def process(self, frame: np.ndarray) -> None:
        self._edge.process(frame)

    def close(self) -> None:
        self._edge.close()


def load_pipeline(config_path: Path, runtime: str, frame_width: int, frame_height: int) -> FramePipeline:
    """Open read, pose (ODK-42) and tracking (ODK-44) on the CPU or GPU."""
    edge = open_pipeline(config_path, runtime)
    info = PipelineInfo(models=edge.models, runtime=edge.runtime,
                        processed_size=processed_size(frame_width, frame_height, edge.config.frame_size))
    return MeasuredPipeline(edge, info)
