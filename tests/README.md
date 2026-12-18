# tests

Tests for the analysis program, the setup tool and the shared code.

`test_environment.py` checks that the environment is set up correctly (Python version, core packages, exactly one ONNX Runtime build) and that `requirements-gpu.lock` lists the same versions as `requirements.lock` apart from ONNX Runtime and the NVIDIA libraries.

Run all tests from the repository root, with the virtual environment active (see [Development setup](../README.md#development-setup) in the main README):

```
python -m pytest
```

Run one file, for example the tracker tests: `python -m pytest tests/tracking/test_config.py -v`.

## Privacy test: no image or video is stored

`test_privacy_no_images.py` checks NFR-14 and PC-2 of the Statement of Work: an analysis run (`python -m analysis.run`) and a setup tool run (`python -m setup_tool.draw_areas`) store no video, image or face crop. Run it on its own with:

```
pytest tests/test_privacy_no_images.py -v
```

How it works:

- Each command runs in its own process on a short generated clip, against a local test server. The setup tool runs without a window: the OpenCV display calls are replaced and the keys and clicks of a full setup are played back.
- The process gets its own empty working, temporary, cache and home folders (through `TEMP`, `TMP`, `TMPDIR`, `XDG_CACHE_HOME`, `LOCALAPPDATA`, `APPDATA`, `HOME` and `USERPROFILE`). The clip and the settings are made before the run in an input folder, which is watched too: a file written beside the clip is checked like any other.
- Every file created or changed in these folders or in the repository is checked for image or video content, by its extension and by its first bytes (`privacy_check.py`), so a frame saved under a harmless name is found too.
- As a second check, the folders are compared before and after the run: the repository must be unchanged, and the working folder may only hold the edited setup file.
- Four runs save a frame on purpose (a JPEG in the working folder, a JPEG named `cache.dat` in the temporary folder, the setup preview as PNG, a PNG beside the input clip) and confirm that the check catches each one.

The analysis runs need the RTMO model at `../models/rtmo-s/end2end.onnx`, next to the repository folder (see the model download in `analysis/README.md`). Without it, those three tests are skipped with the reason "model weights are kept outside the repository"; the setup tool tests still run. The test runs on Windows and Linux.

Limits: a file written and deleted again before the run ends, or a file written to a fixed path outside the watched folders, is not seen. Raw pixel bytes without a file format (for example `frame.tobytes()`) cannot be told apart from other data by their content. The full NFR-14 test with an operating-system file-activity monitor over all folders and a 10-minute run belongs to the acceptance evaluation.

## Sprint 4 test clips

The clips come from [NVIDIA PhysicalAI-SmartSpaces](https://huggingface.co/datasets/nvidia/PhysicalAI-SmartSpaces) (MTMC Tracking 2024), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They are rendered retail recordings from two fixed, angled cameras. Each original MP4 is 1920 × 1080 at 30 FPS and lasts 13:19.80.

Download the original MP4s from the linked source pages and keep them outside the repository. The timestamps below refer to the original files.

| People in view | Source clip | Selected intervals (MM:SS) | Selected duration |
| --- | --- | --- | ---: |
| 1–3 | [scene_072 / camera_0651](https://huggingface.co/datasets/nvidia/PhysicalAI-SmartSpaces/blob/main/MTMC_Tracking_2024/test/scene_072/camera_0651/video.mp4) | 00:00–00:46, 00:51–00:56, 00:59–01:25, 01:34–01:57, 02:07–02:28, 02:40–03:47, 03:58–04:48, 04:59–05:33, 05:50–06:34, 06:48–07:14, 07:51–08:10, 08:20–08:51, 08:58–09:49, 10:54–13:19 | 09:48 |
| 8+ | [scene_080 / camera_0782](https://huggingface.co/datasets/nvidia/PhysicalAI-SmartSpaces/blob/main/MTMC_Tracking_2024/test/scene_080/camera_0782/video.mp4) | 00:00–00:35, 01:26–01:51, 02:22–02:52, 02:54–03:45, 04:21–05:28, 05:35–06:35, 07:34–08:08, 08:17–09:05 | 05:50 |

See [ODK-43](https://hasat.atlassian.net/browse/ODK-43?focusedCommentId=10172) for the clip selection and [ODK-45](https://hasat.atlassian.net/browse/ODK-45) for the performance measurement protocol.
