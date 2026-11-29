"""Test double for an ONNX Runtime session that returns RTMO-style output."""
from types import SimpleNamespace

import numpy as np


class FakeSession:
    """People walk right by 4 model pixels per frame.

    ``people`` is a list of (x, score) in the 640x640 model input; ``absent`` holds
    the frame numbers on which nobody is detected.
    """

    def __init__(self, people, providers=("CPUExecutionProvider",), absent=()):
        self.people = list(people)
        self.providers = list(providers)
        self.absent = set(absent)
        self.frame = 0

    def get_inputs(self):
        return [SimpleNamespace(name="input")]

    def get_providers(self):
        return self.providers

    def run(self, _outputs, feed):
        assert next(iter(feed.values())).shape == (1, 3, 640, 640)
        step = 4 * self.frame
        frame = self.frame
        self.frame += 1
        if frame in self.absent or not self.people:
            return np.empty((1, 0, 5), np.float32), np.empty((1, 0, 17, 3), np.float32)
        boxes = np.array([[[x + step, 100, x + step + 40, 220, score]
                           for x, score in self.people]], dtype=np.float32)
        points = np.tile(np.array([60, 120, 0.9], dtype=np.float32), (1, len(self.people), 17, 1))
        return boxes, points
