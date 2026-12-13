# ODK-58: first end-to-end run, results of run 2

This note records the second run of the whole flow on the team's own mock-store recording ([ODK-58](https://hasat.atlassian.net/browse/ODK-58)), next to [run 1](odk-58-run-1.md). It holds numbers only. The recording stays on team members' computers.

## What changed since run 1

The camera moved during the recording. From about 01:00 on, the picture is shifted by roughly 40 to 290 pixels compared with the frame at second 10, where the entrance line and the aisle area were drawn. A fixed line and a fixed polygon therefore no longer sit on the door and the floor in front of the table. The pull request comment of the person who counted by hand found this, and a frame at 05:00 with the run 1 drawing shows it as well: the table and the door are away from their drawn place.

Run 2 changes two things:

- The `[entrance]` and `[[aisles]]` blocks in the edge configuration are the ones drawn by the person who counted by hand: entrance line `[[1046, 704], [1378, 721]]` with the inward point `[1191, 770]`, and one aisle polygon of ten points for `aisle-1`. Everything else in the configuration is as in run 1.
- The three commands run through [`tools/stabilized.py`](../tools/stabilized.py), the script of the person who counted by hand (for example `python tools\stabilized.py analysis.run --config ... --input ... --runtime gpu`, from the repository root). It aligns every frame to the frame at second 10 in memory (ORB features and a RANSAC homography) before the edge reads it. All 15000 frames found a match. The edge code is unchanged.

**The stabilization is a workaround for this test recording, not part of the product.** The edge in a store has no such step. The lesson for the next recording is a camera that does not move.

## Setup

The input, the machine and the server are those of run 1: `mockstore_s5_20261202.mp4` (10:00, 1920×1080, 25 fps, started on 2026-12-02 at 12:20 store time), an NVIDIA GeForce RTX 3050 Laptop GPU (4 GB), onnxruntime-gpu 1.32.0 with the CUDA provider, and a local `odak-server` that receives the totals every 60 seconds. The start time `2026-12-02T12:20:00` was taken from the run 1 note and the recording page; it was not checked against the exact value of run 1.

## Result

The edge processed 15000 frames and sent 31 times; the server accepted all 31. The run took about 30 minutes, about 8 frames per second on average, against 667 seconds in run 1. The stabilization is the reason. The edge prints no median frame rate, so none is given here.

The server holds one row per store, date and hour, and a new send replaces it. After run 2 it holds 26 entries in hour 12 and 19 visits to `aisle-1` with 134.2 seconds of dwell time in total, an average of 7.1 seconds. These are the same numbers as the output of the commands. I read them from the database; the dashboard screen itself was not opened for run 2.

The manual counts of ODK-57 are 27 entries, 12 aisle visits and an average dwell time of 15.0 seconds.

Run 1 counted 21 entries, 36 aisle visits and an average dwell time of 2.7 seconds. Run 2 counted 26 entries, 19 aisle visits and an average dwell time of 7.1 seconds.

**Entries.** The edge counted one entry fewer than the manual count. In the two windows that the person who counted by hand checked, the result matches: 3 entries between 04:30 and 05:20 (at 04:35.5, 04:36.5 and 04:58.8) and 3 between 06:34 and 06:52 (at 06:37.1, 06:41.6 and 06:47.6). In run 1 the second window had 1. The remaining difference lies outside these two windows. Only the totals of the manual count are available here, so I cannot say which entry is missing.

**Aisle visits and dwell time.** Both are better than in run 1 but still far from the manual values. The list of the 19 visits shows signs of split visits: two visits that end at 418.80 s and 418.88 s, and three pairs that end 1 to 2 seconds apart (249.68 and 251.44 s, 312.72 and 314.24 s, 369.08 and 370.56 s). Two visits last only 0.04 seconds. If these pairs were one visit each, about 15 visits would remain, still more than 12. This agrees with the first guess of the run 1 note (a visit is split when the tracker loses a person). It is not proven: it needs a check of the video at these times. The second guess of the run 1 note (the aisle area differs from what "reaches the table" meant in the manual count) is not excluded either. The camera movement is therefore not the main cause of this difference.

## Checks

- **Visibility.** On the frame at second 10, the entrance line, the aisle area and the table (the shelf of this scene) are all visible from this angle, and the drawing lies on the door sill and on the floor in front of the table.
- **Access.** Not repeated. The accounts and the store are unchanged since run 1, where the account that is not linked got an empty list and a 403 for the store.

## Known limitations and open points

- The stabilization is a workaround, see above.
- `analysis.run` ended with exit code `-1073741819` (a Windows access violation) after it had printed its totals and finished the 31 sends. `analysis.print_entries` and `analysis.print_dwell` ended with exit code 0 on the same input and configuration. The cause of the crash is not known and was not investigated. Bug: [ODK-67](https://hasat.atlassian.net/browse/ODK-67).
- `requirements.lock` and `pyproject.toml` pin the CPU package `onnxruntime`. Installing from them next to `onnxruntime-gpu` removes the CUDA provider, and the edge then refuses `--runtime gpu`. The run used an environment with `onnxruntime-gpu` only. Bug: [ODK-68](https://hasat.atlassian.net/browse/ODK-68).
- The aisle visits are probably split when the tracker loses a person, see above. Bug: [ODK-66](https://hasat.atlassian.net/browse/ODK-66).
- The manual counts exist only as totals. A comparison per event needs the list of the manual entries and visits with times.
