# tools

Helper scripts for the team's test recordings. They are **not part of the product**: the edge in a store has no such step.

## Why they exist

The camera of the first mock-store recording, `mockstore_s5_20261202.mp4` ([ODK-57](https://hasat.atlassian.net/browse/ODK-57)), moved during the session. From about 01:00 on, the picture is shifted by roughly 40 to 290 pixels compared with the frame at second 10, where the entrance line and the aisle area were drawn. Both scripts align every frame to the frame at second 10 (ORB features and a RANSAC homography), so that a fixed line and polygon stay on the door and the floor. The lesson for the next recording is a camera that does not move.

## `stabilized.py`: align in memory

Runs an edge command and aligns each frame in memory before the edge reads it. It writes nothing to disk. Used in run 2 of [ODK-58](https://hasat.atlassian.net/browse/ODK-58) ([`docs/odk-58-run-2.md`](../docs/odk-58-run-2.md)).

```
python tools\stabilized.py analysis.run --config ..\edge.local.toml --input ..\data\clips\mockstore_s5_20261202.mp4 --start-time 2026-12-02T12:20:00 --runtime gpu
```

> **Known problem ([ODK-67](https://hasat.atlassian.net/browse/ODK-67)).** Runs through this script can end with a Windows access violation (exit code -1073741819), at the start or after the totals are printed. The same runs without the script end with exit code 0. Use the stabilized copy from `write_stabilized.py` instead. Details: [`docs/odk-67-exit-code.md`](../docs/odk-67-exit-code.md).

## `write_stabilized.py`: write an aligned copy

Writes the aligned frames to a new video file ([ODK-69](https://hasat.atlassian.net/browse/ODK-69)), so the edge commands read the copy directly, without `stabilized.py`. Run from the repository root:

```
python tools\write_stabilized.py --input ..\data\clips\mockstore_s5_20261202.mp4 --output ..\data\clips\mockstore_s5_20261202_stabilized.mp4
```

- The alignment is the same as in `stabilized.py`: the same reference frame (second 10) and the same code.
- The copy keeps the frame count (15000), the frame rate (25 fps) and the size (1920×1080) of the original, so the times in [`ground-truth/mockstore_s5_20261202.csv`](../ground-truth/mockstore_s5_20261202.csv) stay valid. The script checks this at the end and exits with code 2 if the copy differs.
- The copy is written with OpenCV's `mp4v` codec, so no extra package is needed. It is compressed again, so it is not bit for bit the original picture.
- An existing output file is kept unless `--overwrite` is given. The script writes only the output video, no single frame or image.
- It takes about 12 minutes on a laptop CPU. Close the output file in any video player first; Windows keeps an open file locked.
- It uses the same alignment class (`_Stabilizer`) as `stabilized.py`, so the crash of [ODK-67](https://hasat.atlassian.net/browse/ODK-67) cannot be ruled out while a copy is being written. It was not seen in the full runs made so far. Use a copy only if the script printed `wrote ...` and ended with exit code 0; after a crash, run it again with `--overwrite`. Reading a finished copy does not use this class.

### Known limits

Measured on 18.12.2026 on the mock-store recording:

- **Jitter.** Every frame is aligned on its own, and the estimates differ by a few pixels from frame to frame (ORB features found partly on moving people). The copy therefore shakes slightly although the original camera stood still: about 3 to 4 pixels from one frame to the next, up to about 12, where the original moves 0 to 0.1 pixels. Run 2 of ODK-58 read the same alignment in memory and has the same jitter, so its results (26 of 27 entries) already include it. The demo shows no frame of the recording, so the jitter matters only through the edge results.
- **How the camera moved.** The camera did not only shift: it jumped to a new position about twenty times (60 to 220 pixels within one frame, for example at 01:41, 02:12, 03:18, 06:33 and 07:52), and between the jumps it also drifted slowly, below one pixel per frame (about 75 pixels between 02:58 and 03:06). Giving each still stretch one alignment therefore removes the jitter but misaligns the drifting stretches by up to about 85 pixels; that was tried and dropped. A smoother copy would need the motion between frames to be chained and tied to the reference frame. It is not needed unless the comparison with the manual counts (ODK-73) shows errors caused by the jitter.
- After the alignment, the remaining offset to the reference frame around the door and the table is 0 to 11 pixels (for example 2 at 03:00, 4 at 06:00, 11 at 09:50, where the original is off by 146, 303 and 111).

## Compare event times with the manual counts (ODK-73)

For the single-aisle demo, use the two CSV exports from the same recording and
configuration as the run. See the [demo runbook](../docs/demo-runbook.md) and
[manual counting rules](../ground-truth/README.md). From the repository root:

```powershell
python tools/compare_ground_truth.py ground-truth/mockstore_s5_20261202.csv docs/odk-72/entries.csv docs/odk-72/visits.csv
```

The entry window is inclusive and defaults to ±1 second, the precision of the
manual times. Use `--tolerance 1.5` to check a wider window. A visit needs a
positive time overlap. Each event can match once. The script first maximizes
the number of pairs, then minimizes total entry time error or maximizes total
visit overlap. Two simultaneous events can match two different rows. Timing
alone cannot identify which person is which.

Times in the report are seconds from the start of the file. The quick re-entry
count uses the notes in the manual CSV. Mean dwell includes every visit on each
side, including unmatched visits.
Keep new local exports outside the repository.

## Where the recordings stay

The original and the copy stay in `../data/clips/`, outside every repository. They are never uploaded to a repository, Confluence or cloud storage, and are moved between team members only by cable or USB stick (Written Consent Form, sections 4 and 5).
