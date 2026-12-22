# analysis

The analysis program. It reads the camera video inside the store and produces anonymous, aggregated numbers.

## Run person detection

Run these commands in PowerShell from the repository root. If you already have the project environment from the [root README](../README.md#development-setup) (`requirements.lock`), skip setup. Otherwise create it:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
```

The detection model is **RTMO-s Body7 (640 × 640)**. Download the [OpenMMLab ONNX archive](https://download.openmmlab.com/mmpose/v1/projects/rtmo/onnx_sdk/rtmo-s_8xb32-600e_body7-640x640-dac2bf74_20231211.zip) and extract its `end2end.onnx` file. Keep the model and the [ODK-43 test clips](https://hasat.atlassian.net/browse/ODK-43?focusedCommentId=10172) outside the repository, next to the repository folder:

```
models\rtmo-s\end2end.onnx
data\clips\scene_072_camera_0651.mp4   (1–3 people)
data\clips\scene_080_camera_0782.mp4   (8+ people)
odak-edge\
```

Preview one frame of the crowded clip at 15 seconds. Replace the paths if you saved the files elsewhere.

```powershell
.\.venv\Scripts\python.exe -m analysis.detect_people --input "..\data\clips\scene_080_camera_0782.mp4" --model "..\models\rtmo-s\end2end.onnx" --start-seconds 15 --max-frames 1
```

Green boxes surround detected people. The label is the box confidence. Red dots show keypoints with confidence at least 0.5. Press any key to close a single-frame preview, or **Q** or **Esc** to stop a longer preview.

- To run the whole clip, omit `--start-seconds` and set `--max-frames 0`.
- To print one JSON record per frame without opening a window, add `--json`. Each record has a zero-based `frame_index` and a `people` list. Each person has a `box` in `[x1, y1, x2, y2]` order, a box `score`, and 17 `keypoints` in `[x, y, confidence]` order. Coordinates refer to the source frame and can extend past its edges.
- To adjust how much room the image can use within the model input, set `--frame-size WIDTH HEIGHT`. The image keeps its aspect ratio. The model still receives a 640 × 640 input with gray padding.
- `--refine-upper` is an optional experiment. It runs three extra scans across the upper part of the frame and draws additional detections in cyan. The regular preview uses one full-frame scan.

The script processes video frames in memory.

## Run the test

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_detect_people.py -v
```

The test checks the JSON output for a detected person and an empty frame. It uses simulated model output so it can run without video files or model weights.

## Tracking

`analysis/tracking/` gives each detected person a temporary track number within one camera, so that the same person keeps the same number from frame to frame.

**Privacy.** No appearance or re-identification model is loaded. The tracker uses position and motion only. Track numbers are temporary: they are valid only within one camera and one run, start again from 1 in every run, and are not written to any output except the debug view.

**Source.** The tracking algorithm is OC-SORT (MIT license), copied unchanged from https://github.com/noahcao/OC_SORT at commit `8462e7e729a93ccd3bd995c0a79a890336cb3a0b`. Origin, reason for use and license are recorded in [`tracking/ocsort/NOTICE.md`](tracking/ocsort/NOTICE.md). `PersonTracker` in `tracking/tracker.py` is a thin adapter on top of it.

**One tracker per process.** OC-SORT keeps its track counter on a class, so a second `PersonTracker` in the same process would reset the numbers of the first. Opening a second one while the first is open raises `RuntimeError`. Run each camera in its own process.

**Call it for every frame.** `PersonTracker.update(detections)` must be called for every frame, also when nothing was detected (pass an empty list). Otherwise missing frames are not counted and tracks live too long.

**Settings.** The `[tracker]` table in `config/edge.example.toml` sets these parameters. The defaults in the code are OC-SORT's own. The example file differs in one value: `det_thresh = 0.45` instead of 0.6. The detector keeps people from a box score of 0.5 (`box_score` in the `[detector]` table), so with 0.6 a person scoring between 0.5 and 0.6 would be detected but never get a track number. The pipeline therefore refuses a configuration in which `det_thresh` is not below `box_score`.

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

## Run detection and tracking

`analysis/pipeline.py` runs the person detector of `detect_people.py` unchanged and gives its output to the tracker. `analysis/track_people.py` plays a video through this pipeline and shows the track numbers in the debug view. The console only reports how many frames were processed.

The detector runs on the CPU by default. To use an NVIDIA GPU, create the environment from `requirements-gpu.lock` as described in the [root README](../README.md#gpu-environment-nvidia-only). It holds the GPU build of ONNX Runtime with the CUDA and cuDNN libraries. Never install `requirements.lock` into that environment: the CPU build would hide the GPU build.

The model path comes from the `[detector]` table of the configuration file and is relative to that file. With the example file, the weights are expected in `models\rtmo-s\end2end.onnx` next to the repository folder.

```powershell
.\.venv\Scripts\python.exe -m analysis.track_people --config config\edge.example.toml --input "..\data\clips\scene_072_camera_0651.mp4" --runtime gpu
```

Press **Q** or **Esc** to stop. Use `--start-seconds` to start later in the video. If `--runtime gpu` is given and the detector cannot run on the GPU, the run stops with an error instead of falling back to the CPU.

## Entry counting

`analysis/entries.py` counts one entry each time a tracked person crosses the entrance counting line inwards. The visitor definition is in the Statement of Work (SoW): FR-05 (Scope of Work, Table 8) and "Visitor (entry)" (Acceptance Criteria, Metric definitions).

### Configuration

```toml
[store]
id = "store-01"                    # store code assigned on the server (ODK-51)
time_zone = "Europe/Istanbul"      # store time zone; required by analysis.run (ODK-53)

[entrance]
line = [[700, 820], [1250, 820]]   # the counting line: two points
inside = [975, 600]                # any point on the inward side
dead_band = 10                     # optional, pixels; 10 if left out
confirm_frames = 3                 # optional, observations in a row; 3 if left out
```

All coordinates are pixels of the original video frame. There is one entrance line. Draw the line and the aisle areas with the setup tool ([`setup_tool/README.md`](../setup_tool/README.md), ODK-62) instead of entering the points by hand.

### Rules

- A person stands at the bottom centre of the box (the foot point).
- A person is outside or inside only after the foot point is at least `dead_band` pixels from the line in `confirm_frames` observations in a row. Small movements on the line and a box that jumps for a frame or two (hidden feet) count nothing. The entry has the time of the first of these frames.
- An entry is a change from outside to inside along a path that meets the line segment. Crossing outwards, or passing beyond the ends of the line, counts nothing.
- Someone who goes back outside and enters again is counted again, because people are not re-identified (FR-05; PC-1, SoW Scope of Work).
- An entry event holds only its time. Track numbers stay in memory (PC-1).

### Limitations

- **Every tracked person is treated as a customer.** Excluding staff (FR-12, SoW Table 10) is not built yet.
- A track that is first seen on the inner side is not counted. This happens when the tracker loses a person at the line and gives them a new number, or when a person is first detected past the line.
- A person who only just crosses and stays close to the line, or is seen on one side for fewer than `confirm_frames` frames, is not counted. Larger `dead_band` and `confirm_frames` values give fewer false entries and more missed ones; both defaults still need tuning on labelled recordings.
- People the detector misses are not counted. In a crowd the detector finds only part of the people ([ODK-44](https://hasat.atlassian.net/browse/ODK-44?focusedCommentId=10175)).
- The entry error target (NFR-06, SoW Table 22: at most 15 %, target 10 %) has not been measured yet.

### Check a line on a video

`analysis/print_entries.py` prints the video time of every entry and the totals. It is a development check; the full run command is [`analysis.run`](#send-hourly-totals-to-the-server). Copy the example configuration outside the repository, set the line, and run:

```powershell
.\.venv\Scripts\python.exe -m analysis.print_entries --config ..\edge.local.toml --input "..\data\clips\scene_080_camera_0782.mp4" --runtime gpu --start-seconds 260 --end-seconds 402 --show
```

The model path in a copied configuration is relative to the copy. `--show` opens a window with the line, an arrow to the inside point and the foot points. Press **Q** or **Esc** to stop.

Add `--csv PATH` to save one row per entry to a local file while keeping the terminal report:

```powershell
.\.venv\Scripts\python.exe -m analysis.print_entries --config ..\edge.local.toml --input "..\data\clips\scene_080_camera_0782.mp4" --csv ..\entries.csv
```

The `start_s` column gives the crossing time in seconds from the beginning of the video, even when processing starts later. The name follows the manual [ground-truth schema](../ground-truth/README.md)'s `start` column and uses the `_s` suffix for seconds.

## Aisle dwell time

Add `[dwell]` and one `[[aisles]]` table per aisle to the same edge TOML file used for entry counting. Each aisle has a unique ID and a floor polygon. List the vertices in order around the floor area in pixels of the original video frame. The polygon closes automatically. `frame_pixels` is the default coordinate space. Draw the polygons with the setup tool ([`setup_tool/README.md`](../setup_tool/README.md), ODK-62) instead of entering the points by hand.

```toml
[dwell]
visit_gap_seconds = 1.5

[[aisles]]
id = "aisle-01"
coordinate_space = "frame_pixels"
polygon = [[880, 1025], [1348, 955], [1055, 625], [809, 607], [822, 635], [878, 674]]
```

The counter uses the bottom centre of a person's box. The first frame with that point inside the polygon or on its edge starts the visit. A brief exit or tracking gap shorter than `visit_gap_seconds` counts as part of the same visit when the same track returns. A return at or after the threshold starts another visit. For a sustained exit, the first observed outside frame ends the visit. For an unresolved tracking loss, the last frame seen inside ends it. At the end of the recording, the counter closes outstanding visits using the same end rules. A track seen inside for only one frame can produce a zero-second visit.

**Every tracked person is treated as a customer.** After a tracking loss, a newly visible ID can continue a visit if the time since the last inside observation is shorter than the gap tolerance. The old and new tracks must be each other's only match in the aisle. Their foot points must be within half the narrower box width. When occlusion shifts a box horizontally, the counter also accepts horizontally overlapping boxes if both corresponding ankles stay within that distance. An observed exit or an ambiguous match keeps different IDs separate.

For simultaneous tracks, the counter skips a new visit when the new box overlaps an existing visitor's box by at least 60% of the smaller area and both shoulders, hips and ankles match within one tenth of the narrower box width. Both pose checks require a confidence of at least 0.5 for each joint used. A pair of established visits stays separate when the tracks cross. Two people exchanging places during a loss or receiving nearly identical pose estimates can still be counted as one.

Finished visits expose only the aisle ID, end time and duration in seconds. The caller supplies the time of every frame, including empty frames, and flushes the counter when the run stops.

The example polygon follows the aisle floor between the two shelves in ODK-43 camera 0782. To check it against manual timings, copy `config/edge.example.toml` outside the repository, set the model path, and run the development check:

```powershell
.\.venv\Scripts\python.exe -m analysis.print_dwell --config ..\edge.local.toml --input "..\data\clips\scene_080_camera_0782.mp4" --start-seconds 307 --end-seconds 331
```

The command reports end times relative to the start of the video and processes frames in memory. Add `--show` to open a paused preview with yellow aisle polygons, green foot points inside an aisle, and pink foot points outside. The preview reports closed visits and the last recorded duration. Press **Space** to play or pause, **N** to advance one frame while paused, and **Q** or **Esc** to close. In the console, **Ctrl+C** ends the run at the last processed frame. The command that totals visits per hour and sends them is [`analysis.run`](#send-hourly-totals-to-the-server).

Add `--csv PATH` to save one row per finished visit, including visits closed when the check stops:

```powershell
.\.venv\Scripts\python.exe -m analysis.print_dwell --config ..\edge.local.toml --input "..\data\clips\scene_080_camera_0782.mp4" --csv ..\visits.csv
```

The columns are `aisle_id,start_s,end_s,duration_s`. Start and end are measured in seconds from the beginning of the video. Duration is in seconds.

Both check commands write a header even when there are no events. The CSV files stay local and contain only the listed columns. Choose an output path outside the repository, as the command overwrites an existing file at that path.

## Send hourly totals to the server

`analysis.run` processes a recorded video without opening a window, totals the entries and aisle visits for each hour in store local time, and sends the running totals to the central server in the [aggregate data format v1](https://github.com/odak-analysis/odak-server/blob/main/docs/aggregate-format.md) (ODK-51). Only these numbers leave the store: no image, track number or coordinate is part of a payload (FR-16, FR-17, PC-2), and every payload is checked against the v1 schema (`analysis/schemas/`) before it is sent. Live camera streams are not supported yet.

```powershell
$env:ODAK_EDGE_TOKEN = "<the store's edge token>"
.\.venv\Scripts\python.exe -m analysis.run --config ..\edge.local.toml --input "..\data\clips\mockstore_s5_20261202.mp4" --start-time 2026-12-02T12:20:00 --runtime gpu
```

`--start-time` is the time at which the video started. Without an offset it is read as store time; with an offset (`2026-12-05T11:30:00Z`) it is converted to store time. The time of each frame is the start time plus its position in the video. Dates and hours in the payloads are store local time.

**Configuration** (the same edge TOML file as for counting):

- `[store].time_zone`: the store's IANA time zone, for example `"Europe/Istanbul"`. Required by this command.
- `[server].url`: the address that receives the totals, `https://.../api/edge/aggregates`. Plain `http` is accepted only for `localhost`, `127.0.0.1` and `::1` during development.
- `[server].send_interval_seconds`: how often the running totals are sent, in real seconds. The default is `60`.
- `ODAK_EDGE_TOKEN` (environment variable): the store's edge token. It is never read from a file and never printed or logged.

The totals are sent at every interval and once more when the run ends. Each record is a running total for its hour, not a difference, and the server replaces what it stored. Every hour between the first and the last frame gets a record, with zero counts when nothing happened. An entry counts in the hour in which the line was crossed, and an aisle visit in the hour in which it ended.

**Errors.** A failed send is logged and the totals are sent again at the next interval when the failure is temporary: no connection, a timeout, a server error (5xx), 408 or 429. Any other answer, including a redirect and 400, 401 or 403, will not change by waiting, so the run stops at once with the status and the server's message. (The Jira issue asks for a retry on every failure; this is a deliberate difference.) Redirects are never followed, so the token cannot be sent to another address. Logs go to the console (stderr) only; the run creates no file.

At the end the command prints one line: `frames 50, entries 2, aisle visits 2, sends 11/11`. The exit code is:

- `0`: the run finished and the last send succeeded.
- `1`: the video or the detector failed during the run, or the last send failed temporarily. What was measured until then was still sent.
- `2`: start-up error (arguments, configuration, missing `ODAK_EDGE_TOKEN`, unreadable video). Nothing was processed or sent.
- `3`: the server refused a payload for good.
- `130`: **Ctrl+C**. What was measured until then was still sent.

**Known limit.** Two runs that report the same store hour replace each other's totals for that hour on the server, for example two clips that meet inside one hour. Keep the recordings of one run within their own hours until the live-camera task handles restarts.

To try the command against a real server you need the `odak-server` branch with the receiving endpoint (ODK-55).
