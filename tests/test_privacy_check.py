"""The image and video checker used by the privacy test (ODK-63)."""

import zipfile

import cv2
import numpy as np
import pytest

from tests.privacy_check import check_file, compare, find_images, snapshot

FRAME = np.random.default_rng(0).integers(0, 255, (48, 64, 3), dtype=np.uint8)


@pytest.mark.parametrize("encoding", [".jpg", ".png", ".bmp", ".tiff", ".webp", ".jp2",
                                      ".ppm", ".pgm", ".pfm", ".sr", ".hdr"])
def test_every_opencv_image_format_is_found_by_content(tmp_path, encoding):
    image = FRAME.astype(np.float32) / 255 if encoding in (".pfm", ".hdr") else FRAME
    if encoding == ".pgm":
        image = cv2.cvtColor(FRAME, cv2.COLOR_BGR2GRAY)
    try:
        ok, data = cv2.imencode(encoding, image)
    except cv2.error:
        ok = False
    if not ok:
        pytest.skip(f"this OpenCV build cannot write {encoding}")
    hidden = tmp_path / "frame.dat"  # the name does not give it away
    hidden.write_bytes(data.tobytes())
    finding = check_file(hidden)
    assert finding is not None and "content is a" in finding.reason


@pytest.mark.parametrize("name, fourcc", [("clip.avi", "MJPG"), ("clip.mp4", "mp4v")])
def test_video_files_are_found_by_content(tmp_path, name, fourcc):
    path = tmp_path / name
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*fourcc), 10.0, (64, 48))
    for _ in range(3):
        writer.write(FRAME)
    writer.release()
    hidden = path.rename(tmp_path / "clip.bin")
    finding = check_file(hidden)
    assert finding is not None and "content is a" in finding.reason


def test_a_saved_array_is_found_by_content(tmp_path):
    with open(tmp_path / "frame.bin", "wb") as f:
        np.save(f, FRAME)
    assert "NumPy" in check_file(tmp_path / "frame.bin").reason


@pytest.mark.parametrize("save", [np.savez, np.savez_compressed])
def test_a_saved_array_archive_is_found_by_content(tmp_path, save):
    with open(tmp_path / "cache.dat", "wb") as f:
        save(f, frame=FRAME)
    assert "NumPy array archive" in check_file(tmp_path / "cache.dat").reason


def test_an_ordinary_zip_archive_passes(tmp_path):
    with zipfile.ZipFile(tmp_path / "logs.dat", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("run.txt", "frames 10, entries 0\n")
    assert check_file(tmp_path / "logs.dat") is None


@pytest.mark.parametrize("name", ["frame.JPG", "x.mkv", "dump.npy", "still.heic"])
def test_image_and_video_extensions_are_found_even_when_empty(tmp_path, name):
    (tmp_path / name).write_bytes(b"")
    assert "extension" in check_file(tmp_path / name).reason


@pytest.mark.parametrize("content", [
    b"", b'[store]\nid = "store-01"\n', b"frames 10, entries 0\n",
    b"\xf3\r\r\n" + bytes(12) + b"\xe3" * 40,  # a compiled Python file
    bytes(range(256)),
])
def test_ordinary_files_pass(tmp_path, content):
    (tmp_path / "file.txt").write_bytes(content)
    assert check_file(tmp_path / "file.txt") is None


def test_snapshots_show_created_changed_and_removed_files(tmp_path):
    (tmp_path / "keep.txt").write_text("a")
    (tmp_path / "edit.txt").write_text("a")
    (tmp_path / "gone.txt").write_text("a")
    (tmp_path / ".git").mkdir()
    before = snapshot(tmp_path)
    (tmp_path / "edit.txt").write_text("longer")
    (tmp_path / "gone.txt").unlink()
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "new.png").write_bytes(b"")
    (tmp_path / ".git" / "ignored.jpg").write_bytes(b"")
    changes = compare(before, snapshot(tmp_path))
    assert changes.created == (tmp_path / "sub" / "new.png",)
    assert changes.changed == (tmp_path / "edit.txt",)
    assert changes.removed == (tmp_path / "gone.txt",)
    assert [f.path for f in find_images(changes.written())] == [tmp_path / "sub" / "new.png"]
