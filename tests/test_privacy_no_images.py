"""NFR-14 / PC-2 (ODK-63): an analysis run stores no image or video.

Each command runs in its own process, as it would from a terminal. The process gets
its own empty working, temporary, cache and home folders, so every file it writes
there can be told apart from files of other programs. After the run:

1. every file created or changed in those folders or in the repository is checked
   for image or video content, by its extension as well as its first bytes;
2. as a second check, the folders are compared before and after the run: the
   repository must be unchanged, and nothing may be written in the working folder.

The test input (clip and settings) is created before watching starts and
lies outside the watched folders. A file that is written and deleted again before
the run ends is not seen here; the full NFR-14 test with an operating-system
file-activity monitor is part of the acceptance evaluation.
"""
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

from tests.privacy_check import compare, find_images, snapshot

REPO = Path(__file__).resolve().parents[1]
MODEL = (REPO / "config" / "../../models/rtmo-s/end2end.onnx").resolve()
needs_model = pytest.mark.skipif(not MODEL.exists(),
                                 reason="model weights are kept outside the repository")
FRAMES = 10

ANALYSIS_SETTINGS = """\
[detector]
model_path = "{model}"

[tracker]
det_thresh = 0.45

[store]
id = "store-01"
time_zone = "Europe/Istanbul"

[entrance]
line = [[0, 24], [64, 24]]
inside = [32, 40]
dead_band = 2

[dwell]
visit_gap_seconds = 1.5

[[aisles]]
id = "aisle-01"
polygon = [[10, 25], [55, 25], [55, 45], [10, 45]]

[server]
url = "{url}"
send_interval_seconds = 60
"""

class Sandbox:
    """Own folders for one command run, and what the run wrote."""

    def __init__(self, tmp_path: Path):
        self.input = tmp_path / "input"   # test input, not watched
        self.work = tmp_path / "work"
        self.temp = tmp_path / "temp"
        self.cache = tmp_path / "cache"
        self.home = tmp_path / "home"
        for folder in (self.input, *self.watched, self.cache / "local", self.cache / "roaming"):
            folder.mkdir(parents=True, exist_ok=True)
        self.changes = self.repo_changes = None

    @property
    def watched(self) -> tuple[Path, ...]:
        return self.work, self.temp, self.cache, self.home

    def _environment(self) -> dict[str, str]:
        env = dict(os.environ)
        env.update({
            "PYTHONPATH": str(REPO),             # this checkout, not an installed copy
            "TEMP": str(self.temp), "TMP": str(self.temp), "TMPDIR": str(self.temp),
            "XDG_CACHE_HOME": str(self.cache),
            "LOCALAPPDATA": str(self.cache / "local"), "APPDATA": str(self.cache / "roaming"),
            "HOME": str(self.home), "USERPROFILE": str(self.home),
            # Python's own bytecode files are not frames; not writing them keeps each run
            # fast, since the empty cache folder would otherwise be filled every time.
            "PYTHONDONTWRITEBYTECODE": "1",
            "ODAK_EDGE_TOKEN": "privacy-test-token",
        })
        return env

    def run(self, command: list[str], *, stdin: str | None = None) -> subprocess.CompletedProcess:
        watched_before, repo_before = snapshot(*self.watched), snapshot(REPO)
        result = subprocess.run([sys.executable, *command], cwd=self.work,
                                env=self._environment(), input=stdin, capture_output=True,
                                text=True, timeout=600)
        self.changes = compare(watched_before, snapshot(*self.watched))
        self.repo_changes = compare(repo_before, snapshot(REPO))
        return result

    def assert_no_images(self, edited: tuple[Path, ...] = ()) -> None:
        findings = find_images(self.changes.written() + self.repo_changes.written())
        assert not findings, "image or video written:\n" + "\n".join(map(str, findings))
        repo = self.repo_changes
        assert not (repo.created or repo.changed or repo.removed), f"repository changed: {repo}"
        in_work = [path for path in self.changes.written()
                   if path.is_relative_to(self.work) and path not in edited]
        assert not in_work, f"files written in the working folder: {in_work}"


@pytest.fixture
def sandbox(tmp_path):
    return Sandbox(tmp_path)


@pytest.fixture
def short_clip(sandbox):
    """A 64x48, 10 FPS clip of FRAMES frames, made before any watching starts."""
    path = sandbox.input / "short.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (64, 48))
    for i in range(FRAMES):
        frame = np.full((48, 64, 3), 40 + i * 10, np.uint8)
        cv2.rectangle(frame, (20 + i, 8), (34 + i, 40), (200, 180, 160), -1)
        writer.write(frame)
    writer.release()
    return path


def analysis_command(sandbox, clip, server_url):
    settings = sandbox.input / "edge.toml"
    settings.write_text(ANALYSIS_SETTINGS.format(model=MODEL.as_posix(), url=server_url),
                        encoding="utf-8")
    return ["--config", str(settings), "--input", str(clip),
            "--start-time", "2026-12-05T10:00:00"]


@needs_model
def test_analysis_run_stores_no_image_or_video(sandbox, short_clip, aggregate_server):
    args = analysis_command(sandbox, short_clip, aggregate_server.url)
    result = sandbox.run(["-m", "analysis.run", *args])
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith(f"frames {FRAMES},")
    assert aggregate_server.received  # the run really went through to the end
    sandbox.assert_no_images()
