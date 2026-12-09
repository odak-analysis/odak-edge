# odak-edge

The in-store part of ODAK (Observe, Detect, Analyze, Know). It runs on a computer inside the store, reads the store's existing security cameras and turns the video into anonymous, aggregated numbers. Video never leaves the store. This repository also holds the setup tool that is used to install and configure a store.

The first analysis stage reads a single-camera video and estimates person boxes and body keypoints. See [Run person detection](analysis/README.md) for setup and test instructions and [Aisle dwell time](analysis/README.md#aisle-dwell-time) for aisle configuration and validation. The command that sends hourly totals to the server is described in [Send hourly totals to the server](analysis/README.md#send-hourly-totals-to-the-server).

## Setup

Python 3.11 or newer is required.

```
python -m venv .venv
.venv\Scripts\activate        # Windows; on Linux/macOS: source .venv/bin/activate
pip install -e .[dev]
pytest
```

## Structure

```
odak-edge/
├── analysis/          Analysis program: camera video in, aggregated numbers out
├── setup_tool/        Setup tool: installs and configures the edge module for a store
├── shared/            Code used by both the analysis program and the setup tool
├── tests/             Tests
├── .python-version    Python version of the project (3.13)
├── pyproject.toml     Project settings and direct dependencies
├── requirements.lock  Exact versions of every installed package
├── .gitattributes
├── .gitignore
└── README.md
```

Each folder has a short `README.md` that says what belongs in it.

## Development setup

The project uses **Python 3.13** (64-bit) only. Every machine installs exactly the same package versions from `requirements.lock`, so a result on one laptop can be repeated on another.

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

1. Add or change the package in `pyproject.toml` with an exact version (`==`).
2. Create a fresh environment outside the repository and regenerate the lock file **on Windows**. The lock then includes `colorama`, which `pytest` needs only on Windows; it also installs on Linux. A lock generated on Linux leaves `colorama` out, so it no longer lists every package installed on Windows.

   ```powershell
   py -3.13 -m venv ..\odak-lockenv
   ..\odak-lockenv\Scripts\python -m pip install --upgrade pip
   ..\odak-lockenv\Scripts\python -m pip install ".[dev]"
   ..\odak-lockenv\Scripts\python -m pip freeze --exclude odak-edge > requirements.lock
   ```

3. Put the three comment lines back at the top of `requirements.lock`, run the tests, and commit `pyproject.toml` and `requirements.lock` together.

### Notes

- **CPU only.** The environment uses `onnxruntime` (CPU). GPU support (`onnxruntime-gpu` with CUDA and cuDNN) is added in a separate task only if the Sprint 4 measurements show that a CPU-only laptop cannot reach the minimum speed. Do not install `onnxruntime-gpu` next to `onnxruntime`: the two packages conflict.
- **Linux without a display** (Docker, CI, a server). `opencv-python` needs system libraries for its windows and fails with `ImportError: libxcb.so.1`. On Debian or Ubuntu, install them with `apt-get install libxcb1 libgl1 libglib2.0-0`. Do not switch to `opencv-python-headless` in this repository: it cannot open windows, which the debug views and the setup tool's live preview need.

## Related repositories

| Repository | Content |
|---|---|
| [`odak-server`](https://github.com/odak-analysis/odak-server) | Central server |
| [`odak-dashboard`](https://github.com/odak-analysis/odak-dashboard) | Web dashboard |
| [`odak-docs`](https://github.com/odak-analysis/odak-docs) | Submitted project documents |

## Contributing

Branch, commit, pull request and review rules: https://github.com/odak-analysis/.github/blob/main/CONTRIBUTING.md
