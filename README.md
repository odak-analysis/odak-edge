# odak-edge

The in-store part of ODAK (Observe, Detect, Analyze, Know). It runs on a computer inside the store, reads the store's existing security cameras and turns the video into anonymous, aggregated numbers. Video never leaves the store. This repository also holds the setup tool that is used to install and configure a store.

The first analysis stage reads a single-camera video and estimates person boxes and body keypoints. See [Run person detection](analysis/README.md) for setup and test instructions.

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
├── analysis/      Analysis program: camera video in, aggregated numbers out
├── setup_tool/    Setup tool: installs and configures the edge module for a store
├── shared/        Code used by both the analysis program and the setup tool
├── tests/         Tests
├── .gitattributes
├── .gitignore
└── README.md
```

Each folder has a short `README.md` that says what belongs in it.

## Related repositories

| Repository | Content |
|---|---|
| [`odak-server`](https://github.com/odak-analysis/odak-server) | Central server |
| [`odak-dashboard`](https://github.com/odak-analysis/odak-dashboard) | Web dashboard |
| [`odak-docs`](https://github.com/odak-analysis/odak-docs) | Submitted project documents |

## Contributing

Branch, commit, pull request and review rules: https://github.com/odak-analysis/.github/blob/main/CONTRIBUTING.md
