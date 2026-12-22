"""Checks that the development environment matches the project setup."""

import sys
from importlib import metadata
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def test_python_version_is_3_13():
    assert sys.version_info[:2] == (3, 13)


def test_core_packages_import():
    import cv2
    import filterpy
    import numpy
    import onnxruntime
    import scipy

    assert cv2.__version__ and numpy.__version__
    assert scipy.__version__ and onnxruntime.__version__
    assert filterpy.__version__


def installed(name):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def pins(lock_file):
    lines = (REPO / lock_file).read_text(encoding="utf-8").splitlines()
    return dict(line.split("==") for line in lines if line and not line.startswith("#"))


def test_only_one_onnxruntime_build_is_installed():
    # Both builds write the same "onnxruntime" folder, and pip check does not notice.
    builds = [name for name in ("onnxruntime", "onnxruntime-gpu") if installed(name)]
    assert len(builds) == 1, (f"installed ONNX Runtime builds: {builds}; see README.md > "
                              "GPU environment (NVIDIA only) to repair the environment")


def test_gpu_lock_matches_cpu_lock():
    cpu, gpu = pins("requirements.lock"), pins("requirements-gpu.lock")
    assert cpu.pop("onnxruntime") == gpu.pop("onnxruntime-gpu")
    shared = {name: version for name, version in gpu.items() if not name.startswith("nvidia-")}
    assert shared == cpu
