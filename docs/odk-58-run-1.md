# ODK-58: first end-to-end run, results of run 1

This note records the first run of the whole flow on the team's own mock-store recording ([ODK-58](https://hasat.atlassian.net/browse/ODK-58)). It holds numbers only. The recording stays on team members' computers. The run is not final: the drawing of the entrance line and the aisle area is to be redone by the person who counted by hand, and the run repeated.

## Input and setup

The input is `mockstore_s5_20261202.mp4` from [ODK-57](https://hasat.atlassian.net/browse/ODK-57): 10:00, 1920×1080, 25 fps, started on 2026-12-02 at 12:20 store time (Confluence page "Sprint 5 - First Mock-Store Recording"). The edge ran with `--runtime gpu` on a laptop with an NVIDIA GeForce RTX 3050 Laptop GPU (4 GB), onnxruntime-gpu 1.32.0 with the CUDA provider, and sent to a local `odak-server` (PostgreSQL 17) every 60 seconds. The dashboard is the one of pull request #1 of `odak-dashboard` (ODK-56), merged locally for the run.

The store is `mockstore-s5` (time zone Europe/Istanbul) with one aisle, `aisle-1`. The entrance line was drawn on the empty scene at second 10 with the setup tool (ODK-62), in original-frame pixels: line `[[1041, 693], [1388, 705]]`, inward point `[1140, 852]`. The aisle area is the floor in front of and beside the table, without the floor under the table: `[[966, 723], [871, 880], [210, 805], [353, 688], [566, 702], [485, 759], [798, 789], [866, 709], [964, 726]]`. The tracker, entry and dwell settings are those of `config/edge.example.toml`.

## Result

The edge processed 15000 frames in 667 seconds, about 22.5 frames per second on average, including start-up and the waits of the sends. All 11 sends were accepted by the server. The edge does not print a median frame rate, so none is given here.

The dashboard overview for 2026-12-02, opened with the account linked to the store, shows 21 entries, all in the hour 12 (the other hours are not measured), and 36 visits to the aisle with an average dwell time of 2.7 seconds.

The manual counts of ODK-57 are 27 entries (7 of them quick re-entries), 12 aisle visits and an average dwell time of 15.0 seconds. The edge therefore counted 6 entries fewer (22 %), three times as many visits, and a dwell time about 12 seconds shorter. The cause is not known yet. Two guesses, not checked: visits are split into parts when the tracker loses a person, and the aisle area differs from what was meant by "reaches the table" when counting by hand.

## Access check

The account that is not linked to the store gets an empty list of stores, and the overview address of the store answers 403. The address of a store that does not exist answers 403 with the same empty body, so the answer does not show whether the store exists.

## Next

The person who counted by hand draws the entrance line and the aisle area on the same frame and sends the `[entrance]` and `[[aisles]]` blocks; the run is repeated with them and the two runs are reported next to each other.
