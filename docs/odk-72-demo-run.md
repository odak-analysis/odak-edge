# ODK-72: demo run on the reference laptop

This note records the Sprint 6 demo run on the reference laptop ([ODK-72](https://hasat.atlassian.net/browse/ODK-72)), following the [demo runbook](demo-runbook.md). It holds numbers only. The recording stays on team members' computers.

## Input

`mockstore_s5_20261202_stabilized.mp4`, an offline-aligned copy of the mock-store recording of 02.12.2026 (15000 frames, 25 fps, 1920×1080). Every frame is aligned to the frame at second 10 with `tools/write_stabilized.py` ([ODK-69](https://hasat.atlassian.net/browse/ODK-69)). The file is the copy made for pull request #16, SHA-256 `15d9ce138333a72cd6d65e72540c3be01540935cc41b2e264f6db7668d122e5c`. `tools/stabilized.py` was not used.

## Machine and versions

- Windows 11, NVIDIA GeForce RTX 3050 Laptop GPU (4 GB), driver 621.47.
- A new environment from `requirements-gpu.lock`: Python 3.13, onnxruntime-gpu 1.32.0 with `CUDAExecutionProvider`. `python -m pytest`: 389 passed.
- odak-edge `main` 37fc16e, odak-server 32c2d01 (the branch of pull request #5, merged into `main` afterwards with the same content), odak-dashboard `main` e3cf4d9.

## Setup

- Server and dashboard by sections 3 and 4 of the runbook, with an empty database. `setup_demo` created the demo store, its accounts and the edge token.
- Configuration by section 5.2: store `mockstore-s5` (Europe/Istanbul), entrance line `[[1046, 704], [1378, 721]]` with the inside point `[1191, 770]`, aisle `aisle-1` with the polygon `[[877, 726], [824, 763], [526, 746], [571, 719], [505, 707], [414, 803], [781, 835], [854, 815], [910, 756], [878, 725]]` (run 2 of ODK-58). Both runs and both event lists used this geometry.
- Checked after the runs, on 24.12.2026: the `edge.demo.toml` used by the runs was drawn over the stabilized input at second 10 with the setup tool's frame reading and drawing code (`--at-seconds 10` equivalent, without opening the window). The entrance line lies on the door threshold, the inside point on the store side, and the aisle area on the floor in front of the table. The geometry was not changed.
- The commands of section 6 were run from a script, one after another.

## Result

| Run | Seconds | Average FPS | Exit code | Entries | Aisle visits | Sends accepted |
|---|---|---|---|---|---|---|
| `analysis.run`, first | 594 | 25.3 | 0 | 26 | 19 | 10 of 10 |
| `analysis.run`, second | 587 | 25.6 | 0 | 26 | 19 | 10 of 10 |
| `analysis.print_entries --csv` | 549 | 27.3 | 0 | 26 | | |
| `analysis.print_dwell --csv` | 562 | 26.7 | 0 | | 19 | |

The average FPS is 15000 frames divided by the whole run time, so it includes the start-up.

After the second run the server holds, for 02.12.2026 hour 12, 26 entries and 19 visits to `aisle-1` with 137.48 seconds of dwell time in total, an average of 7.2 seconds. The visit list of `print_dwell` gives the same total. The values were read from the database; the dashboard screens are checked separately (ODK-74).

Stages that ran: video input, person detection (RTMO-s on the GPU), tracking, entrance counting, aisle dwell, hourly totals sent to the server.

The two event lists, for the comparison with the manual counts (ODK-73): [entry times](odk-72/entries.csv) and [aisle visits](odk-72/visits.csv). Times are seconds from the start of the input.

## Known limitations

- The input is an offline-aligned copy of a recording whose camera moved. A store has no such step.
- Aisle areas are drawn in image pixels. Floor-plan mapping (ODK-59) is not done and moves to Sprint 7.
- One recorded camera view, one entrance, one aisle and one store.
- The visit counts are not compared with the manual counts here (ODK-73).
