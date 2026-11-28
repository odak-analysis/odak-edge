"""Checks that the development environment matches the project setup."""

import sys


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
