"""Run an edge command on a stabilized copy of a shaky recording, in memory.

Test-data workaround for ODK-58: the camera of the mock-store recording moved
during the session, so the drawn entrance line and aisle area drift away from
the door and the table. This script warps every frame onto the frame at
--reference-seconds (the frame the geometry was drawn on) before the edge sees
it. Edge code is not changed and no frame is written to disk.

Run from the odak-edge repository root, for example:
  python tools\\stabilized.py analysis.run --config ..\\edge.local.toml --input ..\\data\\clips\\mockstore_s5_20261202.mp4 --start-time ... --runtime gpu
  python tools\\stabilized.py analysis.print_entries --config ... --input ... --runtime gpu
  python tools\\stabilized.py analysis.print_dwell --config ... --input ... --runtime gpu
"""
import runpy
import sys

import cv2
import numpy as np

REFERENCE_SECONDS = 10.0
SCALE = 0.5          # features are found on a half-size grey image
MIN_INLIERS = 60     # below this the last good homography is reused

_Capture = cv2.VideoCapture


class _Stabilizer:
    def __init__(self, reference):
        self.orb = cv2.ORB_create(4000)
        self.matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        self.k0, self.d0 = self._features(reference)
        h, w = reference.shape[:2]
        self.size = (w, h)
        self.up, self.down = np.diag([1 / SCALE, 1 / SCALE, 1.0]), np.diag([SCALE, SCALE, 1.0])
        self.last = np.eye(3)
        self.frames = self.fallbacks = 0

    def _features(self, frame):
        grey = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), None, fx=SCALE, fy=SCALE)
        return self.orb.detectAndCompute(grey, None)

    def __call__(self, frame):
        self.frames += 1
        k1, d1 = self._features(frame)
        H = None
        if d1 is not None and len(k1) >= 8:
            m = self.matcher.match(d1, self.d0)
            if len(m) >= 8:
                src = np.float32([k1[x.queryIdx].pt for x in m]).reshape(-1, 1, 2)
                dst = np.float32([self.k0[x.trainIdx].pt for x in m]).reshape(-1, 1, 2)
                H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 2.0)
                if H is not None and int(mask.sum()) < MIN_INLIERS:
                    H = None
        if H is None:
            self.fallbacks += 1
        else:
            self.last = self.up @ H @ self.down
        return cv2.warpPerspective(frame, self.last, self.size)


_stabilizers = {}


class StabilizedCapture(_Capture):
    def __init__(self, path, *args):
        super().__init__(path, *args)
        key = str(path)
        if key not in _stabilizers:
            ref = _Capture(key)
            ref.set(cv2.CAP_PROP_POS_FRAMES, round(REFERENCE_SECONDS * ref.get(cv2.CAP_PROP_FPS)))
            ok, frame = ref.read()
            ref.release()
            if not ok:
                raise ValueError(f"cannot read the reference frame of {key}")
            _stabilizers[key] = _Stabilizer(frame)
        self._stabilize = _stabilizers[key]

    def read(self, *args):
        ok, frame = super().read(*args)
        return (ok, self._stabilize(frame)) if ok else (ok, frame)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    module = sys.argv[1]
    sys.argv = [module] + sys.argv[2:]
    sys.path.insert(0, ".")  # the odak-edge repository root, where the command is run
    cv2.VideoCapture = StabilizedCapture
    try:
        runpy.run_module(module, run_name="__main__", alter_sys=True)
    finally:
        for s in _stabilizers.values():
            print(f"stabilized {s.frames} frames, {s.fallbacks} without a match", file=sys.stderr)


if __name__ == "__main__":
    main()
