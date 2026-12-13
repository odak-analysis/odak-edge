"""NFR-14 / PC-2 (ODK-63): an analysis run and a setup tool run store no image or video.

Each command runs in its own process, as it would from a terminal. The process gets
its own empty working, temporary, cache and home folders, so every file it writes
there can be told apart from files of other programs. After the run:

1. every file created or changed in those folders or in the repository is checked
   for image or video content, by its extension as well as its first bytes;
2. as a second check, the folders are compared before and after the run: the
   repository must be unchanged, and the working folder may only hold the edited
   setup file.

The test input (clip and analysis settings) is created before watching starts. Its
folder is watched too: the input files are already there and stay unchanged, so only
a file written beside them, such as a frame saved next to the clip, shows up. A file
that is written and deleted again before the run ends, or written outside the watched
folders, is not seen here; the full NFR-14 test with an operating-system file-activity
monitor is part of the acceptance evaluation.
"""
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

from shared.config import load_site_geometry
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

# Starts the analysis command after making it save the first frame, either as a
# JPEG in the working folder or as a JPEG with a harmless name in the temporary folder.
SAVE_ONE_FRAME = """
import sys, tempfile
from pathlib import Path
import cv2
import analysis.pipeline as pipeline

how = sys.argv.pop(1)
original = pipeline.EdgePipeline.process
saved = []

def process(self, frame):
    if not saved:
        if how == "jpeg-in-working-folder":
            cv2.imwrite("frame.jpg", frame)
        else:
            ok, data = cv2.imencode(".jpg", frame)
            (Path(tempfile.gettempdir()) / "cache.dat").write_bytes(data.tobytes())
        saved.append(True)
    return original(self, frame)

pipeline.EdgePipeline.process = process
from analysis import run
sys.exit(run.main(sys.argv[1:]))
"""

# Starts the setup tool without a window: the OpenCV display calls are replaced and
# the keys and clicks of a full setup (entrance, one aisle, save, quit) are played back.
# With "save-preview" the replaced display call also saves the preview it was given.
WINDOWLESS_SETUP = """
import sys, tempfile
from pathlib import Path
import cv2
from setup_tool import draw_areas

save_preview = sys.argv.pop(1) == "save-preview"
actions = iter([
    (ord("e"), ()),
    (-1, ((4, 14), (60, 14), (30, 23))),
    (ord("a"), ()),
    (13, ((10, 25), (50, 25), (50, 44), (10, 44))),
    (ord("s"), ()),
    (ord("q"), ()),
])
callbacks, shown = [], []

def wait_key(delay):
    if delay == 1:
        return -1
    key, clicks = next(actions)
    for x, y in clicks:
        callbacks[0](cv2.EVENT_LBUTTONDOWN, x, y, 0, None)
    return key

def imshow(_name, image):
    if save_preview and not shown:
        ok, data = cv2.imencode(".png", image)  # imwrite cannot write to non-ASCII paths on Windows
        (Path(tempfile.gettempdir()) / "preview.png").write_bytes(data.tobytes())
    shown.append(image.shape)

cv2.namedWindow = lambda *args: None
cv2.setMouseCallback = lambda _name, callback: callbacks.append(callback)
cv2.imshow = imshow
cv2.waitKey = wait_key
cv2.getWindowProperty = lambda *args: 1
cv2.destroyWindow = lambda *args: None
code = draw_areas.main(sys.argv[1:])
print(f"previews shown {len(shown)}")
sys.exit(code)
"""

# Saves one frame as a PNG at the path given as the first argument.
SAVE_FRAME_AT = """
import sys
from pathlib import Path
import cv2
import numpy as np

ok, data = cv2.imencode(".png", np.zeros((48, 64, 3), np.uint8))
Path(sys.argv[1]).write_bytes(data.tobytes())
"""


class Sandbox:
    """Own folders for one command run, and what the run wrote."""

    def __init__(self, tmp_path: Path):
        self.input = tmp_path / "input"   # test input, made before watching starts
        self.work = tmp_path / "work"
        self.temp = tmp_path / "temp"
        self.cache = tmp_path / "cache"
        self.home = tmp_path / "home"
        for folder in (*self.watched, self.cache / "local", self.cache / "roaming"):
            folder.mkdir(parents=True, exist_ok=True)
        self.changes = self.repo_changes = None

    @property
    def watched(self) -> tuple[Path, ...]:
        return self.input, self.work, self.temp, self.cache, self.home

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


def setup_command(sandbox, clip):
    settings = sandbox.work / "edge.toml"  # edited by the tool, so it is watched too
    settings.write_text('[store]\nid = "store-01"\n', encoding="utf-8")
    return settings, ["--config", str(settings), "--input", str(clip), "--at-seconds", "0.5"]


@needs_model
def test_analysis_run_stores_no_image_or_video(sandbox, short_clip, aggregate_server):
    args = analysis_command(sandbox, short_clip, aggregate_server.url)
    result = sandbox.run(["-m", "analysis.run", *args])
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith(f"frames {FRAMES},")
    assert aggregate_server.received  # the run really went through to the end
    sandbox.assert_no_images()


def test_setup_tool_run_stores_no_image_or_video(sandbox, short_clip):
    settings, args = setup_command(sandbox, short_clip)
    result = sandbox.run(["-c", WINDOWLESS_SETUP, "show-only", *args], stdin="aisle-01\n")
    assert result.returncode == 0, result.stderr
    assert "previews shown" in result.stdout and "previews shown 0" not in result.stdout
    entrance, aisles = load_site_geometry(settings)  # the full setup was saved ...
    assert entrance is not None and [aisle.id for aisle in aisles] == ["aisle-01"]
    sandbox.assert_no_images(edited=(settings,))     # ... as settings text only


# The checks above must fail when a frame is saved: these runs save one on purpose.

@needs_model
@pytest.mark.parametrize("how, reason", [
    ("jpeg-in-working-folder", r"frame\.jpg: image or video extension"),
    ("jpeg-with-harmless-name-in-temp", r"cache\.dat: content is a JPEG image"),
])
def test_check_fails_when_the_analysis_run_saves_one_frame(sandbox, short_clip,
                                                           aggregate_server, how, reason):
    args = analysis_command(sandbox, short_clip, aggregate_server.url)
    result = sandbox.run(["-c", SAVE_ONE_FRAME, how, *args])
    assert result.returncode == 0, result.stderr
    with pytest.raises(AssertionError, match=reason):
        sandbox.assert_no_images()


def test_check_fails_when_the_setup_tool_saves_its_preview(sandbox, short_clip):
    settings, args = setup_command(sandbox, short_clip)
    result = sandbox.run(["-c", WINDOWLESS_SETUP, "save-preview", *args], stdin="aisle-01\n")
    assert result.returncode == 0, result.stderr
    with pytest.raises(AssertionError, match=r"preview\.png: image or video extension"):
        sandbox.assert_no_images(edited=(settings,))


def test_check_fails_when_a_frame_is_saved_beside_the_input_clip(sandbox, short_clip):
    result = sandbox.run(["-c", SAVE_FRAME_AT, str(short_clip.with_name("short.png"))])
    assert result.returncode == 0, result.stderr
    with pytest.raises(AssertionError, match=r"short\.png: image or video extension"):
        sandbox.assert_no_images()
