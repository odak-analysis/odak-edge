"""Find image or video files written during a run (ODK-63, NFR-14).

A file counts as an image or video when its extension says so or when its first
bytes match a known image or video format, so a frame saved under another name is
still found.
"""
from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path

IMAGE_VIDEO_EXTENSIONS = frozenset({
    # images, including every format OpenCV can write
    ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".gif", ".bmp", ".dib", ".webp", ".tif",
    ".tiff", ".jp2", ".j2k", ".jpx", ".pbm", ".pgm", ".ppm", ".pnm", ".pxm", ".pam",
    ".pfm", ".sr", ".ras", ".exr", ".hdr", ".pic", ".heic", ".heif", ".avif", ".ico",
    # videos and raw frame dumps
    ".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm", ".flv", ".mpg", ".mpeg", ".ts",
    ".wmv", ".3gp", ".h264", ".h265", ".hevc", ".yuv", ".raw", ".npy", ".npz",
})

_RIFF_KINDS = {b"WEBP": "WebP image", b"AVI ": "AVI video"}
_ISO_BOXES = (b"ftyp", b"moov", b"mdat", b"wide")


def detect_format(head: bytes, size: int) -> str | None:
    """Name the image or video format that ``head`` (the first bytes of a file) starts with."""
    if head.startswith(b"\xff\xd8\xff"):
        return "JPEG image"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG image"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "GIF image"
    if head.startswith(b"BM") and len(head) >= 6 and int.from_bytes(head[2:6], "little") == size:
        return "BMP image"
    if head.startswith(b"RIFF") and head[8:12] in _RIFF_KINDS:
        return _RIFF_KINDS[head[8:12]]
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "TIFF image"
    if head.startswith(b"\x00\x00\x00\x0cjP  "):
        return "JPEG 2000 image"
    if len(head) >= 3 and head[0:1] == b"P" and head[1:2] in b"1234567" and head[2:3] in b" \t\r\n":
        return "PNM image"
    if head[:3] in (b"PF\n", b"Pf\n"):
        return "PFM image"
    if head.startswith(b"\x59\xa6\x6a\x95"):
        return "Sun raster image"
    if head.startswith(b"\x76\x2f\x31\x01"):
        return "OpenEXR image"
    if head.startswith((b"#?RADIANCE", b"#?RGBE")):
        return "Radiance HDR image"
    if head[4:8] in _ISO_BOXES:
        return "MP4/MOV/HEIC media"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "Matroska/WebM video"
    if head.startswith(b"FLV\x01"):
        return "FLV video"
    if head.startswith((b"\x00\x00\x01\xba", b"\x00\x00\x01\xb3")):
        return "MPEG video"
    if head.startswith(b"\x93NUMPY"):
        return "NumPy array"
    return None


def is_numpy_archive(path: Path) -> bool:
    """Whether ``path`` is a ZIP archive holding NumPy arrays (``np.savez``), whatever its name."""
    try:
        with zipfile.ZipFile(path) as archive:
            return any(name.endswith(".npy") for name in archive.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


@dataclass(frozen=True)
class Finding:
    path: Path
    reason: str

    def __str__(self) -> str:
        return f"{self.path}: {self.reason}"


def check_file(path: Path) -> Finding | None:
    """Report ``path`` if its extension or its content shows an image or video."""
    path = Path(path)
    if path.suffix.lower() in IMAGE_VIDEO_EXTENSIONS:
        return Finding(path, f"image or video extension {path.suffix}")
    try:
        with open(path, "rb") as f:
            head = f.read(32)
        size = path.stat().st_size
    except OSError as error:  # a file we cannot read cannot be cleared either
        return Finding(path, f"could not be read: {error}")
    kind = detect_format(head, size)
    if kind is None and head.startswith(b"PK\x03\x04") and is_numpy_archive(path):
        kind = "NumPy array archive"
    return Finding(path, f"content is a {kind}") if kind else None


Snapshot = dict[Path, tuple[int, int]]


def snapshot(*folders: Path, skip: tuple[str, ...] = (".git",)) -> Snapshot:
    """Size and modification time of every file under ``folders``."""
    files: Snapshot = {}
    for folder in folders:
        for path in Path(folder).rglob("*"):
            if any(part in skip for part in path.relative_to(folder).parts):
                continue
            if path.is_file():
                stat = path.stat()
                files[path] = (stat.st_size, stat.st_mtime_ns)
    return files


@dataclass(frozen=True)
class Changes:
    created: tuple[Path, ...]
    changed: tuple[Path, ...]
    removed: tuple[Path, ...]

    def written(self) -> tuple[Path, ...]:
        return self.created + self.changed


def compare(before: Snapshot, after: Snapshot) -> Changes:
    """Files created, changed or removed between two snapshots."""
    return Changes(
        created=tuple(sorted(set(after) - set(before))),
        changed=tuple(sorted(p for p in set(after) & set(before) if after[p] != before[p])),
        removed=tuple(sorted(set(before) - set(after))),
    )


def find_images(paths) -> list[Finding]:
    """Check every path; return one finding per image or video file."""
    return [finding for finding in map(check_file, paths) if finding]
