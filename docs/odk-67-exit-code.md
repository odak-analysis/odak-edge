# ODK-67: access violation with tools/stabilized.py

The crash comes with `tools/stabilized.py`. The same runs without the script end with exit code 0.

The crash is random. A run with the script can also end with exit code 0, as R3 did. So R3 does not contradict the short trials.

## Full runs

| Run | Input | Script | Exit code | Seconds | Last line |
|---|---|---|---|---|---|
| R1 | `mockstore_s5_20261202.mp4` | no | 0 | 509.3 | `frames 15000, entries 22, aisle visits 23, sends 9/9` |
| R2 | `mockstore_s5_20261202_stabilized.mp4` | no | 0 | 515.2 | `frames 15000, entries 26, aisle visits 29, sends 9/9` |
| R3 | `mockstore_s5_20261202.mp4` | yes | 0 | 1411.1 | `frames 15000, entries 26, aisle visits 19, sends 24/24` |
| R4 | `mockstore_s5_20261202_stabilized.mp4` | yes | -1073741819 | 5.2 | (no output) |

The stabilized copy (R2) gave 29 aisle visits and the in-memory alignment (R3) gave 19, with the same configuration and 26 entries in both. The reason was not checked.

R3 ended with 0 after all 15000 frames. R4 crashed before any output. Its traceback shows "Garbage-collecting" at `tools/stabilized.py` line 49.

## Short trials

| Trial (11 s clips, two pairs of 20 s) | Exit 0 | Exit 0xC0000005 |
|---|---|---|
| `analysis.run --runtime gpu`, original, with the script | 1 | 11 |
| `analysis.run --runtime gpu`, original, without the script | 10 | 0 |
| `analysis.run --runtime gpu`, stabilized copy, without the script | 8 | 0 |
| Frame loop with the script's class; only OpenCV and NumPy, forced garbage collection | 16 | 8 |
| Frame loop with plain `cv2.VideoCapture`; all edge modules imported, forced garbage collection | 24 | 0 |

0xC0000005 and -1073741819 are the same code.

## Conditions

- Date of the full runs: 2026-12-22.
- Reference laptop with an RTX 3050 Laptop GPU (4 GB), driver 621.47.
- Python 3.13.13, opencv-python 4.14.0.94, numpy 2.5.5, onnxruntime-gpu 1.32.0.
- Packages of `requirements-gpu.lock`.
- The sends went to a local stand-in server, not to a real server.

Command without the script:

```
python -X faulthandler -m analysis.run --config <cfg> --input <video> --start-time 2026-12-02T12:20:00 --runtime gpu
```

With the script, `-m analysis.run` is replaced by `tools\stabilized.py analysis.run`.

## Not known

**Not known:** which OpenCV call damages memory. The script's class uses ORB, BFMatcher, findHomography and warpPerspective. Loops over single OpenCV calls did not crash, but they were few. Do not name a specific OpenCV function as the cause.

## What to use instead

Use the stabilized copy written by `tools/write_stabilized.py`. Read it without `tools/stabilized.py`.
