# Demo runbook (Sprint 6)

This runbook takes a team member from a clean Windows laptop to a finished end-to-end run of ODAK on the first mock-store recording, and to the screen recording of that run that is shown at the end-of-semester demonstration (ODK-71, ODK-77).

**The demonstration itself is not live.** The course asks for screen recordings instead of a live demo: the slot is at most 15 minutes, and an end-to-end part of about 60 seconds goes at the end (SE 4910 Week 12 lecture). The run below is therefore done before the demonstration, in the rehearsal (ODK-76), and recorded. Where the laptop runs during the demonstration, if at all, is decided in the Sprint 6 Technical Meeting: _to be filled in after the meeting_.

## 1. Privacy rules for the whole run

The mock-store recording may be seen only by the project team and the advisor (Written Consent Form, sections 4 and 5). The screen recording is shown to other people, so:

- Never use `--show` on the edge commands, and never open the video file in a player while recording the screen. The screen recording shows only terminals and the dashboard.
- The setup tool shows a video frame. Draw the demo store's areas before the screen recording starts (section 5.2). To show store setup in the screen recording, use the public ODK-43 clip instead (section 7, scene 1).
- `setup_demo` prints the edge token. Run it before the screen recording starts, and do not run it on a projector or a shared screen.
- The screen recording stays on team computers and the demo USB stick; it is not put in a repository (ODK-77).

## 2. Machine and folders

The run is done on the reference laptop: Windows 11, NVIDIA GeForce RTX 3050 Laptop GPU, NVIDIA driver 580 or newer. It needs:

- Python 3.13, PostgreSQL 16 or newer, Node.js 24 and Git.
- The three repositories, the recording and the model next to each other:

```
<work folder>\
  odak-edge\         git clone https://github.com/odak-analysis/odak-edge
  odak-server\       git clone https://github.com/odak-analysis/odak-server
  odak-dashboard\    git clone https://github.com/odak-analysis/odak-dashboard
  data\clips\mockstore_s5_20261202_stabilized.mp4   (by USB only, ODK-69)
  data\clips\scene_080_camera_0782.mp4              (public ODK-43 clip)
  models\rtmo-s\end2end.onnx                        (RTMO-s weights, ODK-42)
  edge.demo.toml                                    (section 5.2)
```

The stabilized copy is made from the original recording with `tools/write_stabilized.py` ([tools/README.md](../tools/README.md)) if it is missing. Check it: 15000 frames, 25 fps, 1920×1080.

## 3. Server

Follow the odak-server README, sections 1 to 4 ([Development setup](https://github.com/odak-analysis/odak-server#development-setup)): PostgreSQL database, virtual environment, `.env`. Then, in `odak-server` with the environment active:

```powershell
python manage.py migrate
python manage.py setup_demo
```

`setup_demo` asks for the passwords of `demo-manager` and `demo-outsider` (or reads `ODAK_DEMO_MEMBER_PASSWORD` and `ODAK_DEMO_OUTSIDER_PASSWORD`) and prints the edge token once. Keep the token for section 6; it cannot be shown again. The command can be run again at any time: it creates no duplicates, keeps passwords and keeps the token. If the token is lost, run `python manage.py setup_demo --new-token`; the old token then stops working. Details: odak-server README, [Demo store](https://github.com/odak-analysis/odak-server#demo-store).

An admin account (`python manage.py createsuperuser`) is needed only to look at the data in `/admin/`; it is not used in the demo.

Start the server and leave this terminal open:

```powershell
python manage.py runserver
```

## 4. Dashboard

Follow the odak-dashboard README, [Development setup](https://github.com/odak-analysis/odak-dashboard#development-setup): `npm ci`, `DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost:5173` in the server's `.env`, then:

```powershell
npm run dev
```

**Do not run `npm run test-data`.** It creates the test store `store-01` and sends made-up numbers; the demo shows only the numbers of the real run.

## 5. Edge

### 5.1 Environment

Follow the odak-edge README, [GPU environment (NVIDIA only)](../README.md#gpu-environment-nvidia-only). The last command must list `CUDAExecutionProvider`.

### 5.2 Configuration

Copy `config/edge.example.toml` to `..\edge.demo.toml` and change these parts. The entrance line and the aisle area are the ones of ODK-58 run 2; they are drawn on the frame at second 10, the reference frame of the stabilized copy.

```toml
[detector]
model_path = "models/rtmo-s/end2end.onnx"   # relative to edge.demo.toml

[store]
id = "mockstore-s5"
time_zone = "Europe/Istanbul"

[entrance]
line = [[1046, 704], [1378, 721]]
inside = [1191, 770]

[[aisles]]
id = "aisle-1"
coordinate_space = "frame_pixels"
polygon = [[877, 726], [824, 763], [526, 746], [571, 719], [505, 707], [414, 803], [781, 835], [854, 815], [910, 756], [878, 725]]

[server]
url = "http://localhost:8000/api/edge/aggregates"
```

Store and aisle IDs must be exactly `mockstore-s5` and `aisle-1`; with the example's `store-01` or `aisle-01` the server refuses the data (400). Keep only the `[[aisles]]` block above.

To check or redraw the areas, use the setup tool ([setup_tool/README.md](../setup_tool/README.md)) with `--at-seconds 10`, off the screen recording (section 1).

## 6. Run

In `odak-edge`, with the GPU environment active:

```powershell
$env:ODAK_EDGE_TOKEN = "<the token printed by setup_demo>"
python -m analysis.run --config ..\edge.demo.toml --input "..\data\clips\mockstore_s5_20261202_stabilized.mp4" --start-time 2026-12-02T12:20:00 --runtime gpu
```

`--start-time` is the time at which the recording started (02.12.2026 12:20, ODK-57). On the RTX 3050 laptop this run took 627 seconds for the 10-minute recording (ODK-67, run R2, with the visit counting of ODK-66). It ended with `frames 15000, entries 26, aisle visits 19, sends 11/11` and exit code 0 (`$LASTEXITCODE`). The number of aisle visits can differ slightly: another full check with the same counting gave 18 (review of odak-edge #22). Values around 28 mean that the clone is older than ODK-66; run `git pull`. The number of sends depends on how long the run takes, because the edge sends every 60 seconds and once at the end. The meaning of the other exit codes is in [analysis/README.md](../analysis/README.md#send-hourly-totals-to-the-server).

For the event-by-event comparison with the manual counts (ODK-73), `analysis.print_entries` and `analysis.print_dwell` list the edge's events ([analysis/README.md](../analysis/README.md)); never use `--show` with them. With `--csv PATH` (ODK-70) they also save the events to a local file. Choose a path outside the repository; an existing file at that path is overwritten.

## 7. Screen recording

Record with the Windows Snipping Tool (**Win+Shift+R**, then select the screen area) or the Xbox Game Bar (**Win+Alt+R**). Close every other window first, and turn off notifications. Record the scenes in this order (ODK-77). Cut out waiting time, and say on screen where time was cut.

| # | Scene | What is on the screen |
|---|---|---|
| 1 | Store setup (F6) | The setup tool on the public ODK-43 clip (`scene_080_camera_0782.mp4 --at-seconds 307`, a copy of `config/edge.example.toml`): draw an entrance line and one aisle area, save. Not on the mock-store recording (section 1). |
| 2 | Edge run | The command of section 6 starting, and its final line. |
| 3 | Sends accepted | The server terminal with `POST /api/edge/aggregates` answered `200`. |
| 4 | Dashboard | Sign in as `demo-manager`, open `mockstore-s5` for 02.12.2026 (`/stores/mockstore-s5?date=2026-12-02`): entries, aisle visits, average dwell time for 12:00. |
| 5 | Manual counts | The dashboard values next to the manual counts of `ground-truth/mockstore_s5_20261202.csv` (27 entries, 7 of them quick re-entries; 12 aisle visits; 15.0 s average dwell time). Say which differences are known (ODK-66, ODK-73). |
| 6 | Access check | Sign out, sign in as `demo-outsider`: the store list is empty and `/stores/mockstore-s5` is refused. |

Watch the finished video once from start to end and check that no frame of the mock-store recording appears in it.

## 8. When something fails

| Problem | What to do |
|---|---|
| `--runtime gpu` stops with `GPU requested but ONNX Runtime has no CUDA provider` | Repair the environment as in the README GPU section (uninstall both ONNX Runtime builds, install `requirements-gpu.lock`). |
| No GPU available | Run with `--runtime cpu` in a CPU environment ([README, step 2](../README.md#2-create-the-environment-once-per-clone)). It is much slower: about 6 frames per second on a Core Ultra 7 255H laptop, so about 40 minutes for the recording. Cut the waiting time from the screen recording. |
| Run ends with `401` | The token in `ODAK_EDGE_TOKEN` is wrong or was replaced. Run `setup_demo --new-token` and use the new token. |
| Run ends with `400` | Store or aisle ID in `edge.demo.toml` is not `mockstore-s5` / `aisle-1`. |
| Run ends with `403` | The token belongs to another store; use the token that `setup_demo` printed for `mockstore-s5`. |
| Run ends with exit code `-1073741819` | Known defect of `tools/stabilized.py` (ODK-67), which this runbook does not use. Check that the command is the one of section 6, without that script, and run it again. If it happens without the script, report it in ODK-67. |
| Dashboard sign-in fails with a CSRF error | `DJANGO_CSRF_TRUSTED_ORIGINS` in the server's `.env` is missing `http://localhost:5173`; restart the server. |
| `setup_demo` warns that an account cannot sign in or is staff | Fix the account in `/admin/` (an admin account is needed); the command does not change existing accounts. |
| Anything fails on the demonstration day | Play the screen recording from the USB stick (ODK-77). |

## 9. Repeating the run

The rehearsal can be repeated without resetting anything. Running `setup_demo` again changes nothing. Running `analysis.run` again with the same `--start-time` sends the totals of the same hour again, and the server replaces what it stored, so the dashboard shows the latest run.

## 10. Load the recorded totals without a run

[odk-72-demo-totals.json](odk-72-demo-totals.json) holds the hourly totals of the demo run of [ODK-72](https://hasat.atlassian.net/browse/ODK-72) in the [aggregate data format](https://github.com/odak-analysis/odak-server/blob/main/docs/aggregate-format.md): 02.12.2026, hour 12, 26 entries, 19 visits to `aisle-1` and 137.48 seconds of dwell time. With it a team member can check the dashboard without the recording, a GPU or the database of the reference laptop (ODK-74).

Set up the server and the dashboard (sections 3 and 4). Then, in `odak-edge`, in PowerShell:

```powershell
$env:ODAK_EDGE_TOKEN = "<the token printed by setup_demo>"
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/edge/aggregates -Headers @{ Authorization = "Bearer $env:ODAK_EDGE_TOKEN" } -ContentType "application/json" -InFile docs\odk-72-demo-totals.json | ConvertTo-Json -Compress
```

The answer is `{"stored":{"entries":1,"aisles":1}}`. The dashboard then shows for 02.12.2026 26 entries, all in hour 12, and 19 visits to `aisle-1` with an average of 7.2 seconds.

- This checks the server and the dashboard, not the edge. It does not replace the run of section 6 in the screen recording.
- The server replaces what it stored for the same hour. Do not send the file to the reference laptop's server after a newer run.
- `sent_at` is the time the file was written, not the time of the run.
- If a later run becomes the demo run, update the file and the numbers in this section.
