# Ground truth for the team's own recordings

Manual counts of the team's mock-store recordings. They are the reference values that the edge module's results are compared with (for example in ODK-58). The recordings themselves are never stored in this repository; they stay on team members' computers in `../data/clips/`.

## mockstore_s5_20261202.csv (ODK-57)

Counts for `mockstore_s5_20261202.mp4`, the first mock-store recording, made on 02.12.2026 in a classroom on campus with 4 participants. The recording session is described on the Confluence page "Sprint 5 - First Mock-Store Recording".

### Columns

| Column | Meaning |
|---|---|
| `id` | `E<n>` entry, `V<n>` aisle visit, `PB<n>` pass-by |
| `person` | Participant code `P1`–`P4`; no names are used |
| `type` | `entry`, `aisle_visit` or `pass_by` |
| `start` | Time in the video file (mm:ss) when the event starts |
| `end` | For aisle visits, the time the visit ends; empty otherwise |
| `duration_s` | For aisle visits, `end` − `start` in seconds; empty otherwise |
| `note` | Quick re-entries, people moving together, and how an end time was taken |

### Counting rules

- **Entry:** the person crosses the door threshold inwards (the entrance line). Exits are not counted. A person who leaves and comes back is counted again; a re-entry within a few seconds of the exit is marked "quick re-entry".
- **Aisle visit:** the aisle is the table on the left. A visit starts when the person reaches the table and ends when they leave it. For five visits (V2–V6) the moment of leaving the table was not noted; their end is the time the person left the store, so these dwell times may be a few seconds too long.
- **Pass-by:** the person walks past the door outside without crossing the threshold.
- Times are read by eye in a video player and are accurate to about ±1 s.
- The events lie between 01:12 and 08:48 of the file; the scene is empty before and after.

### Totals

| Item | Value |
|---|---|
| Entries | 27 (7 of them quick re-entries) |
| Aisle visits | 12 |
| Average aisle dwell time | 15.0 s |
| Pass-bys | 6 |
| Most people in the store at once | 3 |
