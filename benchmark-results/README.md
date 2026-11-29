# Sprint 4 benchmark on the reference laptop (ODK-45)

The records are in `sprint4-reference-laptop.jsonl`, one JSON object per line, written by `python -m analysis.benchmark` on 29.11.2026 from commit `d1af61d`. The first line is the idle power baseline and the next two are the speed runs.

## Setup

The machine is the reference laptop named in ODK-45: Intel Core i7-11800H, NVIDIA GeForce RTX 3050 Laptop GPU 4 GB, 16 GB RAM, Windows 11. It stayed on AC power with the Windows "Balanced" power plan and was not used during the measurements. The environment is Python 3.13.13 with the ODK-38 locked versions, except that `onnxruntime` is replaced by `onnxruntime-gpu==1.32.0` so that the detector runs on the GPU; OpenCV is 4.14.0. The detector ran on `CUDAExecutionProvider`. ONNX Runtime placed some shape operations on the CPU, as it usually does.

Both clips are rendered 1920×1080, 30 FPS clips from NVIDIA PhysicalAI-SmartSpaces (see the section "Sprint 4 test clips" in `tests/README.md`, from ODK-43). Each run reads one uninterrupted segment of its clip and loops over it for at least 10 minutes: `scene_072_camera_0651.mp4` from 655 s to 799 s for 1–3 people, and `scene_080_camera_0782.mp4` from 260 s to 402 s for 8+ people. Frames are resized to 640×360 before the RTMO-s pose model (`end2end.onnx`) and then passed to OC-SORT tracking.

## Results

On the 1–3 people clip the median speed was 27.52 FPS over 16,466 frames (600 s of processing, 4 passes over the segment). On the 8+ people clip it was 27.75 FPS over 16,423 frames (600 s, 4 passes). The first 30 frames of each run are left out of the median as warm-up.

Both runs meet the O5 target of 10 FPS, and so also the O5 minimum of 5 FPS.

The average power of the CPU package plus the GPU was 28.37 W on the 1–3 people run (CPU 13.51 W, GPU 14.86 W) and 27.48 W on the 8+ people run (CPU 13.15 W, GPU 14.33 W). With the laptop idle for 5 minutes beforehand it was 12.06 W (CPU 11.10 W, GPU 0.96 W), so processing added about 16 W and 15 W over idle.

## What these numbers do and do not cover

Only reading the video, pose detection and tracking are timed. Floor mapping, role separation and aggregation are not built yet and are not part of the numbers, so the full pipeline will be slower than this.

The power is read from a HWiNFO log (2 s polling, about 300 samples per run) and covers only the CPU package and the GPU. The display, memory, storage and power conversion losses are not included, so the figures are a lower bound of what the laptop draws from the wall. HWiNFO's "Total System Power" sensor reads about 0.36 W on this laptop and cannot be used for wall power.

The 8+ people run does not show the cost of a real crowd. On that clip the model finds a median of 3 people per frame while the labels have a median of 10 (measured in ODK-44, Jira comment 10175). The similar speeds of the two runs should not be read as speed being independent of crowd size.

These are rendered clips. A run on real camera footage has not been done.

## How to repeat the runs

Start HWiNFO in sensors mode and start its CSV logging before the first command; keep it running until the last one. Then, from the repository root and with the clips from ODK-43 in `../data/clips/`:

```
python -m analysis.benchmark idle --minutes 5 --machine "<machine>" --power-plan Balanced --out benchmark-results/<name>.jsonl

python -m analysis.benchmark run --config config/edge.example.toml --clip ../data/clips/scene_072_camera_0651.mp4 --input-type rendered --crowd 1-3 --segment 655 799 --min-minutes 10 --runtime gpu --machine "<machine>" --power-plan Balanced --out benchmark-results/<name>.jsonl

python -m analysis.benchmark run --config config/edge.example.toml --clip ../data/clips/scene_080_camera_0782.mp4 --input-type rendered --crowd 8+ --segment 260 402 --min-minutes 10 --runtime gpu --machine "<machine>" --power-plan Balanced --out benchmark-results/<name>.jsonl

python -m analysis.benchmark power --hwinfo-log <hwinfo log>.csv --results benchmark-results/<name>.jsonl
```

`--runtime cpu` runs the detector on the CPU instead. The `power` command fails if the log does not cover a whole run, so a log that was started late or stopped early never gives a partial average.
