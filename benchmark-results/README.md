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

# Sprint 4 benchmark on a CPU-only laptop (ODK-41)

The records are in `sprint4-cpu-only-laptop.jsonl`, written by `python -m analysis.benchmark` with `--issue ODK-41` on 29.11.2026 from commit `5899a24`. No power was measured (not part of ODK-41), so `avg_power_w` stays empty and there is no idle line.

## Setup

The machine is Batıkan's laptop, which has no dedicated GPU: Intel Core Ultra 7 255H (16 cores: 6 performance, 8 efficient, 2 low-power), integrated Intel Arc 140T graphics (not used), 32 GB RAM, Windows 11 Home. It stayed on AC power with the Windows "Balanced" power plan and was not used during the measurements. The environment is Python 3.13.3 with the ODK-38 locked versions, including the CPU build `onnxruntime==1.32.0`; the detector ran on `CPUExecutionProvider`.

Everything else is the same as on the reference laptop: the same two clips and segments, the same `config/edge.example.toml`, the same RTMO-s model and OC-SORT settings, and frames resized to 640×360.

## Results

On the 1–3 people clip the median speed was 2.16 FPS over 4,290 frames (2,017 s of processing, 1 pass over the segment). On the 8+ people clip it was 2.07 FPS over 4,230 frames (2,086 s, 1 pass). Both runs finished without a crash. The first 30 frames of each run are left out of the median as warm-up.

Both runs are below the O5 minimum of 5 FPS: without a GPU this laptop reaches less than half of the minimum, about 13 times slower than the reference laptop on its GPU (27.52 and 27.75 FPS).

Each run took about 34 minutes instead of 10, because the benchmark always reads the whole segment at least once and a segment of about 4,300 frames takes that long at about 2 FPS.

## What these numbers do and do not cover

The limits in the section above apply here too: only reading, pose detection and tracking are timed, the 8+ people clip does not show the cost of a real crowd, and these are rendered clips.

No optimization was tried (lower resolution, frame skipping, a smaller model, or ONNX Runtime thread settings); that is outside ODK-41. During the runs the CPU was only about half busy, so the default ONNX Runtime settings may not use this processor well.

## How to repeat the runs

Use the commands of the reference laptop section with `--runtime cpu`, `--issue ODK-41` and `--out benchmark-results/sprint4-cpu-only-laptop.jsonl`, and skip the `idle` and `power` commands.
