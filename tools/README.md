# tools

Helper scripts for the team's test recordings. They are **not part of the product**: the edge in a store has no such step.

## Why they exist

The camera of the first mock-store recording, `mockstore_s5_20261202.mp4` ([ODK-57](https://hasat.atlassian.net/browse/ODK-57)), moved during the session. From about 01:00 on, the picture is shifted by roughly 40 to 290 pixels compared with the frame at second 10, where the entrance line and the aisle area were drawn. Both scripts align every frame to the frame at second 10 (ORB features and a RANSAC homography), so that a fixed line and polygon stay on the door and the floor. The lesson for the next recording is a camera that does not move.

## `stabilized.py`: align in memory

Runs an edge command and aligns each frame in memory before the edge reads it. It writes nothing to disk. Used in run 2 of [ODK-58](https://hasat.atlassian.net/browse/ODK-58) ([`docs/odk-58-run-2.md`](../docs/odk-58-run-2.md)).

```
python tools\stabilized.py analysis.run --config ..\edge.local.toml --input ..\data\clips\mockstore_s5_20261202.mp4 --start-time 2026-12-02T12:20:00 --runtime gpu
```

## `write_stabilized.py`: write an aligned copy

Writes the aligned frames to a new video file ([ODK-69](https://hasat.atlassian.net/browse/ODK-69)), so the edge commands read the copy directly, without `stabilized.py`. Run from the repository root:

```
python tools\write_stabilized.py --input ..\data\clips\mockstore_s5_20261202.mp4 --output ..\data\clips\mockstore_s5_20261202_stabilized.mp4
```

- The alignment is the same as in `stabilized.py`: the same reference frame (second 10) and the same code.
- The copy keeps the frame count (15000), the frame rate (25 fps) and the size (1920×1080) of the original, so the times in [`ground-truth/mockstore_s5_20261202.csv`](../ground-truth/mockstore_s5_20261202.csv) stay valid. The script checks this at the end and exits with code 2 if the copy differs.
- The copy is written with OpenCV's `mp4v` codec, so no extra package is needed. It is compressed again, so it is not bit for bit the original picture.
- An existing output file is kept unless `--overwrite` is given. The script writes only the output video, no single frame or image.
- It takes several minutes on a laptop CPU.

## Where the recordings stay

The original and the copy stay in `../data/clips/`, outside every repository. They are never uploaded to a repository, Confluence or cloud storage, and are moved between team members only by cable or USB stick (Written Consent Form, sections 4 and 5).
