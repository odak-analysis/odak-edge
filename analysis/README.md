# analysis

The analysis program. It reads the camera video inside the store and produces anonymous, aggregated numbers.

## Run person detection

Run these commands in PowerShell from the repository root. If you already have a virtual environment with OpenCV and ONNX Runtime, skip setup.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install opencv-python onnxruntime
```

The detection model is **RTMO-s Body7 (640 × 640)**. Download the [OpenMMLab ONNX archive](https://download.openmmlab.com/mmpose/v1/projects/rtmo/onnx_sdk/rtmo-s_8xb32-600e_body7-640x640-dac2bf74_20231211.zip) and extract its `end2end.onnx` file. Keep the model and the [ODK-43 test clips](https://hasat.atlassian.net/browse/ODK-43?focusedCommentId=10172) outside the repository.

Preview one frame of the crowded clip at 15 seconds. Replace the paths if you saved the files elsewhere.

```powershell
.\.venv\Scripts\python.exe .\analysis\detect_people.py --input "..\test-data\odk-43\8-kisi-test.mp4" --model "..\models\rtmo-s\end2end.onnx" --start-seconds 15 --max-frames 1
```

Green boxes surround detected people. The label is the box confidence. Red dots show keypoints with confidence at least 0.5. Press any key to close a single-frame preview, or **Q** or **Esc** to stop a longer preview.

- To run the whole clip, omit `--start-seconds` and set `--max-frames 0`.
- To print one JSON record per frame without opening a window, add `--json`. Each record has a zero-based `frame_index` and a `people` list. Each person has a `box` in `[x1, y1, x2, y2]` order, a box `score`, and 17 `keypoints` in `[x, y, confidence]` order. Coordinates refer to the source frame and can extend past its edges.
- To adjust how much room the image can use within the model input, set `--frame-size WIDTH HEIGHT`. The image keeps its aspect ratio. The model still receives a 640 × 640 input with gray padding.
- `--refine-upper` is an optional experiment. It runs three extra scans across the upper part of the frame and draws additional detections in cyan. The regular preview uses one full-frame scan.

The script processes video frames in memory.

## Run the test

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The test checks the JSON output for a detected person and an empty frame. It uses simulated model output so it can run without video files or model weights.

## Tracking

`analysis/tracking/` gives each detected person a temporary track number within one camera, so that the same person keeps the same number from frame to frame.

**Privacy.** No appearance or re-identification model is loaded. The tracker uses position and motion only. Track numbers are temporary: they are valid only within one camera and one run, start again from 1 in every run, and are not written to any output except the debug view.

**Source.** The tracking algorithm is OC-SORT (MIT license), copied unchanged from https://github.com/noahcao/OC_SORT at commit `8462e7e729a93ccd3bd995c0a79a890336cb3a0b`. Origin, reason for use and license are recorded in [`tracking/ocsort/NOTICE.md`](tracking/ocsort/NOTICE.md). `PersonTracker` in `tracking/tracker.py` is a thin adapter on top of it.

**One tracker per process.** OC-SORT keeps its track counter on a class, so a second `PersonTracker` in the same process would reset the numbers of the first. Opening a second one while the first is open raises `RuntimeError`. Run each camera in its own process.

**Call it for every frame.** `PersonTracker.update(detections)` must be called for every frame, also when nothing was detected (pass an empty list). Otherwise missing frames are not counted and tracks live too long.

**Settings.** The `[tracker]` table in `config/edge.example.toml` sets these parameters. The defaults are OC-SORT's own.

| Setting | Meaning |
|---|---|
| `det_thresh` | Detections scoring at or below this are left out of the main matching. With `use_byte`, those scoring above 0.1 can still extend an existing track, so they can appear in the output. |
| `max_age` | Frames a person may go unseen before the track is dropped. |
| `min_hits` | Matched frames in a row before a track number is shown. In the first `min_hits` frames of a run every new track is shown at once. |
| `iou_threshold` | Minimum box overlap to match a detection to a track. |
| `delta_t` | Frames back used to estimate a person's direction of motion. |
| `asso_func` | Overlap measure for the later matching rounds (BYTE and re-matching of unmatched tracks): `iou`, `giou`, `diou`, `ciou` or `ct_dist`. The first round always uses IoU. |
| `inertia` | Weight of the motion direction when matching. |
| `use_byte` | Also match low-score detections (BYTE association). |

**Debug view.** `tracking/debug_view.py` draws `#<track_id>` and a box on a copy of a frame. It never writes anything to disk.
