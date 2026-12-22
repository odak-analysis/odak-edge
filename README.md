# odak-edge

The in-store part of ODAK (Observe, Detect, Analyze, Know). It runs on a computer inside the store, reads the store's existing security cameras and turns the video into anonymous, aggregated numbers. Video never leaves the store. This repository also holds the setup tool that is used to install and configure a store.

The first analysis stage reads a single-camera video and estimates person boxes and body keypoints. See [Run person detection](analysis/README.md) for setup and test instructions and [Aisle dwell time](analysis/README.md#aisle-dwell-time) for aisle configuration and validation. The command that sends hourly totals to the server is described in [Send hourly totals to the server](analysis/README.md#send-hourly-totals-to-the-server).

The steps from a clean laptop to the end-to-end demo run and its screen recording, with the server and the dashboard, are in the [demo runbook](docs/demo-runbook.md).

## Structure

```
odak-edge/
├── analysis/              Analysis program: camera video in, aggregated numbers out
├── setup_tool/            Setup tool: installs and configures the edge module for a store
├── shared/                Code used by both the analysis program and the setup tool
├── tests/                 Tests
├── .python-version        Python version of the project (3.13)
├── pyproject.toml         Project settings and direct dependencies
├── requirements.lock      Exact versions of every installed package (CPU)
├── requirements-gpu.lock  The same versions with the GPU build of ONNX Runtime (NVIDIA)
├── .gitattributes
├── .gitignore
└── README.md
```

Each folder has a short `README.md` that says what belongs in it.

## Development setup

The project uses **Python 3.13** (64-bit) only. Every machine installs exactly the same package versions from a lock file, so a result on one laptop can be repeated on another: `requirements.lock` for the CPU, `requirements-gpu.lock` for an NVIDIA GPU. Both list the same versions; only the ONNX Runtime build differs.

### 1. Install Python 3.13

- **Windows:** install Python 3.13 from [python.org](https://www.python.org/downloads/). Check with `py -3.13 --version`.
- **Linux:** install Python 3.13 with the distribution's package manager or [pyenv](https://github.com/pyenv/pyenv). Check with `python3.13 --version`.

### 2. Create the environment (once per clone)

Windows (PowerShell), from the repository root:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.lock
```

If PowerShell blocks `Activate.ps1`, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and try again.

Linux, from the repository root:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.lock
```

#### GPU environment (NVIDIA only)

To run the detector on an NVIDIA GPU (`--runtime gpu`), install `requirements-gpu.lock` instead of `requirements.lock`, in a new or emptied environment. It brings `onnxruntime-gpu` and the CUDA and cuDNN libraries with fixed versions; no separate CUDA installation is needed, only an NVIDIA driver that supports CUDA 13: version 580 or newer, and preferably the latest, because the pinned CUDA libraries are version 13.5.

```powershell
py -3.13 -m venv --clear .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-gpu.lock
python -c "import onnxruntime as ort; print(ort.get_available_providers())"
```

`--clear` empties an existing `.venv`, for example the CPU environment of step 2; without it the CPU build stays next to the GPU build. On Linux, use the Linux commands above with `python3.13 -m venv --clear .venv` and `requirements-gpu.lock`. The last command must list `CUDAExecutionProvider`. Installing `requirements-gpu.lock` again later keeps the GPU build.

Never install `requirements.lock` into a GPU environment: `onnxruntime` and `onnxruntime-gpu` write the same `onnxruntime` folder, the CPU build then hides the GPU build, and `--runtime gpu` stops with `GPU requested but ONNX Runtime has no CUDA provider`. To repair such an environment, or to turn a CPU environment into a GPU one, remove both builds first and then install the GPU lock:

```
python -m pip uninstall -y onnxruntime onnxruntime-gpu
python -m pip install -r requirements-gpu.lock
```

In a GPU environment on a computer without an NVIDIA GPU, `tests/benchmark/test_load_pipeline.py::test_real_model_loads_on_gpu` fails because the detector cannot run on the GPU; use the CPU environment there.

### 3. Run the tests

With the environment active, from the repository root:

```
python -m pytest
```

### 4. Run a script

With the environment active, run scripts as modules from the repository root so that `analysis`, `setup_tool` and `shared` can be imported (for `analysis/<script>.py`):

```
python -m analysis.<script> --help
```

Do not run `python analysis/<script>.py`: Python then looks for imports in `analysis/` instead of the repository root, and `import shared` fails.

Keep videos and model files (`.onnx`) outside the repository. `.gitignore` blocks them, and camera footage must never be committed.

### Add or update a dependency

1. Add or change the package in `pyproject.toml` with an exact version (`==`). ONNX Runtime is not in `dependencies`: the `cpu` extra holds `onnxruntime` and the `gpu` extra holds `onnxruntime-gpu`, because only one of them may be installed. Always install exactly one of them with the project: `.[cpu,dev]` or `.[gpu,dev]`. Without an extra no ONNX Runtime is installed, and `.[cpu,gpu]` installs both builds.
2. Create a fresh environment outside the repository and regenerate the lock file **on Windows**. The lock then includes `colorama`, which `pytest` needs only on Windows; it also installs on Linux. A lock generated on Linux leaves `colorama` out, so it no longer lists every package installed on Windows.

   ```powershell
   py -3.13 -m venv ..\odak-lockenv
   ..\odak-lockenv\Scripts\python -m pip install --upgrade pip
   ..\odak-lockenv\Scripts\python -m pip install ".[cpu,dev]"
   ..\odak-lockenv\Scripts\python -m pip freeze --exclude odak-edge | Out-File -Encoding ascii requirements.lock
   ```

3. Regenerate the GPU lock in a second fresh environment. `-c requirements.lock` keeps every shared package at the version of the CPU lock, so the two files differ only in ONNX Runtime and the NVIDIA libraries.

   ```powershell
   py -3.13 -m venv ..\odak-lockenv-gpu
   ..\odak-lockenv-gpu\Scripts\python -m pip install --upgrade pip
   ..\odak-lockenv-gpu\Scripts\python -m pip install ".[gpu,dev]" -c requirements.lock
   ..\odak-lockenv-gpu\Scripts\python -m pip freeze --exclude odak-edge | Out-File -Encoding ascii requirements-gpu.lock
   ```

   `Out-File -Encoding ascii` writes the file without the byte order mark that the `>` redirect of PowerShell adds; Git turns the Windows line endings into LF on commit (`.gitattributes`).

4. Put the comment lines back at the top of both lock files (three in `requirements.lock`, four in `requirements-gpu.lock`), run the tests, and commit `pyproject.toml`, `requirements.lock` and `requirements-gpu.lock` together.

### Notes

- **CPU or GPU.** `requirements.lock` uses `onnxruntime` (CPU) and works on every laptop. `requirements-gpu.lock` uses `onnxruntime-gpu` with CUDA and cuDNN for NVIDIA GPUs; see "GPU environment (NVIDIA only)" above. Never install both in one environment.
- **Linux without a display** (Docker, CI, a server). `opencv-python` needs system libraries for its windows and fails with `ImportError: libxcb.so.1`. On Debian or Ubuntu, install them with `apt-get install libxcb1 libgl1 libglib2.0-0`. Do not switch to `opencv-python-headless` in this repository: it cannot open windows, which the debug views and the setup tool's live preview need.

## Related repositories

| Repository | Content |
|---|---|
| [`odak-server`](https://github.com/odak-analysis/odak-server) | Central server |
| [`odak-dashboard`](https://github.com/odak-analysis/odak-dashboard) | Web dashboard |
| [`odak-docs`](https://github.com/odak-analysis/odak-docs) | Submitted project documents |

## Contributing

Branch, commit, pull request and review rules: https://github.com/odak-analysis/.github/blob/main/CONTRIBUTING.md
