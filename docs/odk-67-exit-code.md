# ODK-67: access violation with tools/stabilized.py

The crash comes with `tools/stabilized.py`. The same runs without the script end with exit code 0.

The crash is random. A full run with the script can also end with exit code 0, as R3 did in a first set of runs.

## Full runs

| Run | Input | Script | Exit code | Seconds | Last line |
|---|---|---|---|---|---|
| R1 | `mockstore_s5_20261202.mp4` | no | 0 | 574.0 | `frames 15000, entries 22, aisle visits 23, sends 10/10` |
| R2 | `mockstore_s5_20261202_stabilized.mp4` | no | 0 | 627.0 | `frames 15000, entries 26, aisle visits 19, sends 11/11` |
| R3 | `mockstore_s5_20261202.mp4` | yes | -1073741819 | 1627.6 | `frames 15000, entries 26, aisle visits 16, sends 28/28` |
| R4 | `mockstore_s5_20261202_stabilized.mp4` | yes | -1073741819 | 1367.4 | `frames 15000, entries 31, aisle visits 16, sends 23/23` |

R3 and R4 processed all 15000 frames, printed the totals and then ended with an access violation. Their traceback shows "Garbage-collecting".

The stabilized copy (R2) and the in-memory alignment (R3) both gave 26 entries, but 19 and 16 aisle visits, with the same configuration. R4 aligns the already stabilized copy a second time and gave 31 entries. The reason for these differences was not checked.

## Short trials

The short trials ran on commit 58d18d2.

| Trial (11 s clips, two pairs of 20 s) | Exit 0 | Exit 0xC0000005 |
|---|---|---|
| `analysis.run --runtime gpu`, original, with the script | 1 | 11 |
| `analysis.run --runtime gpu`, original, without the script | 10 | 0 |
| `analysis.run --runtime gpu`, stabilized copy, without the script | 8 | 0 |
| Frame loop with the script's class; only OpenCV and NumPy, forced garbage collection | 16 | 8 |
| Frame loop with plain `cv2.VideoCapture`; all edge modules imported, forced garbage collection | 24 | 0 |

0xC0000005 and -1073741819 are the same code.

## Conditions

- Date of the full runs: 2026-12-22 to 2026-12-23, on commit 17a1c7b (`main` 37fc16e merged into this branch).
- Input of R2 and R4: the stabilized copy of ODK-69 with SHA-256 `15d9ce138333a72cd6d65e72540c3be01540935cc41b2e264f6db7668d122e5c`.
- A first set of runs on 2026-12-22 on commit 58d18d2, with another stabilized copy made by the same script, gave the exit codes 0, 0, 0 and -1073741819 (R1 to R4). Its visit counts differ because the visit logic changed with ODK-66. In that set, R4 crashed after 5.2 seconds, before any output, so a crash can also come at the start of a run, before any totals are sent.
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

**Not known:** which OpenCV call damages memory. The script's class uses ORB, BFMatcher, findHomography and warpPerspective. Loops over single OpenCV calls did not crash, but they were few.

## What to use instead

Use the stabilized copy written by `tools/write_stabilized.py`. Read it without `tools/stabilized.py`.

`write_stabilized.py` uses the same alignment class (`_Stabilizer`), so a crash while a copy is being written cannot be ruled out. It was not seen in the full runs made so far. Reading a finished copy does not use this class. How to check a new copy: [`tools/README.md`](../tools/README.md#write_stabilizedpy-write-an-aligned-copy).
