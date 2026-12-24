# ODK-73: initial results against the manual counts

The reference demo uses the stabilized development recording of 2 December 2026.
It gives initial Sprint 6 results. NFR-06 and NFR-08 are measured separately on
the held-out CVAT test set in Sprint 11.

## Run and method

The [ODK-72 demo](https://hasat.atlassian.net/wiki/spaces/O/pages/40009729)
on the reference laptop reported 26 entries, 19 visits and 137.48 s total dwell.
The results below use the reference laptop's [entries](https://github.com/odak-analysis/odak-edge/blob/226c093bf9dfa7105ee00cca166bb5348b7c43ec/docs/odk-72/entries.csv)
and [visits](https://github.com/odak-analysis/odak-edge/blob/226c093bf9dfa7105ee00cca166bb5348b7c43ec/docs/odk-72/visits.csv)
from PR #24. Their counts and total dwell agree with the demo database.

Run [the comparison tool](../tools/README.md#compare-event-times-with-the-manual-counts-odk-73)
on the two exports and the [manual CSV](../ground-truth/mockstore_s5_20261202.csv).
Times below are seconds from the start of the video. The comparison pairs
events once each. Entries use the manual precision of ±1 s. Visits need
positive overlap. Ties in pair count favor the smallest total entry error
or largest total visit overlap. Timing cannot establish identity.

| Event | Manual | Edge | Matched | Missed | Extra |
|---|---:|---:|---:|---:|---:|
| Entries | 27 | 26 | 22 | 5 | 4 |
| Aisle visits | 12 | 19 | 11 | 1 | 8 |

## Entries

At 05:39 the [manual CSV](../ground-truth/mockstore_s5_20261202.csv) records
two people entering together. E16 and E17 each matched a separate detection
(339.64 s and 339.88 s). Both count toward the 22 matches. The shared manual
timestamp leaves the order of the two people unknown.

Four of seven quick re-entries matched (E11, E19, E21, E22). The difference
of one in the totals hides several timing and counting differences.

| Manual time | Edge time | Observation |
|---|---|---|
| E4 157, E24 465, E27 489 | missing | At each quick return the sampled foot points stayed near the line before moving inside. They reached about 8, 1 and 8 pixels outside respectively at 0.2 s sampling. The counter requires three consecutive outside observations beyond the 10 px dead band. A short unconfirmed exit is plausible. |
| E25 474, E26 483 | 475.84, 484.12 | The nearest detections are 1.84 and 1.12 s late. Both fall outside the default window. The cause of the delay is unknown. |
| E5 166 | 166.44 and 166.64 | One manual event, two detections 0.20 s apart. Two tracks are visible shortly afterwards. A duplicate is possible. |
| E19 386 | 383.80 and 385.64 | The earlier detection follows a brief return to the inside of the line during the exit. The later detection is closer to the recorded re-entry. |

With a ±2 s window, E25 and E26 also match. That gives 24 pairs, three
misses and two extras. The quick re-entry count stays at four.

## Visits

**Demo slide — dwell time limitation.** Manual dwell averaged 15.00 s across
12 visits. The edge averaged 7.24 s across 19 visits. Five manual visits
(V2–V6) ended at store exit. Time spent elsewhere after leaving the aisle
may have raised the manual average by an unknown amount.
See the [counting notes](../ground-truth/README.md).

V2 (122–129) had no overlapping
visit. The available evidence does not establish why it was missed.

**ODK-66.** V10 (360–380) matched one visit at 359.92–381.00. V11
(411–419) matched one at 412.20–418.84. Neither interval contains a second
visit. The two potential splits in [ODK-58](odk-58-run-2.md) are absent
in the reference run. V7 and V8 still have separate, overlapping visits.

Each of the eight extra visits is listed below. A local check of the counter
at each start distinguished a continuing track from a newly appearing one.
The manual rule is reaching the table. The edge counts a foot point inside
the polygon, including its boundary. A gap of at least 1.5 s can reopen a
visit even on the same track.

| Extra interval (s) | Evidence and interpretation |
|---|---|
| 83.92–86.28 | The same track returns at 91.96 after last being inside at 86.24. Likely a split of V1 after leaving the polygon. |
| 91.96–94.08 | Overlaps the longer V1 match (91.76–94.72). The earlier track returns while another is active. A duplicate is possible. The physical cause is unknown. |
| 181.08–188.88 | A new track starts 0.44 s after the V3 match ends at 180.64, within manual V3. Likely a split. |
| 210.76–212.88 | In the local replay the same track returns at 215.84 after last being inside at 212.84. Likely a split of V4 across the polygon boundary. |
| 215.68–215.76 | A different track is inside for 0.08 s. A boundary crossing or duplicate is possible. Cause unknown. |
| 241.72–242.84 | A second track enters while the visit starting at 238 is active. Two people are together. The later fragment at 249.84–251.44 also overlaps both manual visits. The allocation to V5 and V6 is ambiguous. |
| 244.68–244.72 | The track last inside at 242.80 returns for one frame. Likely a split caused by another brief polygon crossing after the gap expired. |
| 246.88–246.92 | The same track returns again for one frame, 2.20 s later. Likely another split of the same visit. |

For V5 and V6 the maximum-overlap pairing assigns the two longer intervals
(238–249.68 and 249.84–251.44). The shorter fragments are extra under that
rule. The timing and track continuity do not establish that the polygon is
too large. Its position relative to the table remains an open question.

## Local replay check

The local GPU replay used the same demo settings and all 15,000 frames.
All 26 entry times, all 19 visit ends and 18 visit starts agreed. The extra
visit during V4 started at 210.72 s locally and 210.76 s on the reference
laptop. This one frame at 25 fps accounts for the full difference between
137.52 s locally and 137.48 s on the reference laptop. All pairings stayed
the same. The track observations above come from the local replay.
