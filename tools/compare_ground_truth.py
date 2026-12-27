"""Compare a single-aisle recording's manual events with ODK-70 exports."""

import argparse
import csv
import math
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

from scipy.optimize import linear_sum_assignment


@dataclass(frozen=True)
class Event:
    start: float
    end: float | None = None
    label: str = ""
    quick: bool = False

    def __str__(self):
        times = f"{self.start:.3f}"
        if self.end is not None:
            times += f"-{self.end:.3f}"
        return f"{self.label} {times}".strip()


def seconds(value):
    minutes, seconds = value.split(":")
    return int(minutes) * 60 + int(seconds)


def read_csv(path, required):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"{path}: expected columns {sorted(required)}")
        yield from reader


def manual_events(path):
    entries, visits = [], []
    for row in read_csv(path, {"type", "id", "start", "end", "note"}):
        start = seconds(row["start"])
        if row["type"] == "entry":
            quick = "quick re-entry" in row["note"].lower()
            entries.append(Event(start, label=row["id"], quick=quick))
        elif row["type"] == "aisle_visit":
            visits.append(Event(start, seconds(row["end"]), row["id"]))
        elif row["type"] != "pass_by":
            raise ValueError(f"Unknown manual event: {row['type']}")
    return entries, visits


def match(manual, edge, tolerance):
    """Maximize pair count first, then minimize entry error or maximize overlap."""
    if not manual or not edge:
        return {}
    costs = []
    for ref in manual:
        row = []
        for event in edge:
            if ref.end is None:
                delta = abs(ref.start - event.start)
                row.append(delta if delta <= tolerance else math.inf)
            else:
                overlap = min(ref.end, event.end) - max(ref.start, event.start)
                row.append(-overlap if overlap > 0 else math.inf)
        costs.append(row)

    # One dummy column per manual event allows any number of misses.
    # Its cost exceeds the total possible variation across valid pairs.
    bound = max((abs(x) for row in costs for x in row if math.isfinite(x)), default=0)
    penalty = (bound + 1) * len(manual)
    rows, columns = linear_sum_assignment([row + [penalty] * len(manual) for row in costs])
    return {i: j for i, j in zip(rows, columns) if j < len(edge)}


def report(title, manual, edge, tolerance):
    pairs = match(manual, edge, tolerance)
    used = set(pairs.values())
    print(f"{title}: {len(pairs)} matched, {len(manual)-len(pairs)} missed, "
          f"{len(edge)-len(used)} extra (seconds)")
    for i, ref in enumerate(manual):
        if i in pairs:
            print(f"  matched {ref} -> {edge[pairs[i]]}")
        else:
            print(f"  missed {ref}")
    for j, event in enumerate(edge):
        if j not in used:
            print(f"  extra {event}")
    if title == "Entries":
        quick = [i for i, ref in enumerate(manual) if ref.quick]
        print(f"Quick re-entries: {sum(i in pairs for i in quick)}/{len(quick)}")


def average(visits):
    if not visits:
        return "n/a"
    return f"{mean(v.end - v.start for v in visits):.3f} s"


def read_visits(path):
    visits = []
    aisles = set()
    for row in read_csv(path, {"aisle_id", "start_s", "end_s", "duration_s"}):
        aisles.add(row["aisle_id"])
        start, end = float(row["start_s"]), float(row["end_s"])
        if not math.isclose(end - start, float(row["duration_s"]), abs_tol=1e-6):
            raise ValueError(f"{path}: duration disagrees with start and end at {start}")
        visits.append(Event(start, end))
    if len(aisles) > 1:
        raise ValueError("The manual counts cover a single aisle")
    return visits


def compare(manual, entries, visits, tolerance=1.0):
    if not math.isfinite(tolerance) or tolerance < 1:
        raise ValueError("Entry tolerance must be finite and at least 1 second")
    refs, stays = manual_events(manual)
    detected = [Event(float(r["start_s"])) for r in read_csv(entries, {"start_s"})]
    observed = read_visits(visits)
    for event in refs + stays + detected + observed:
        if not math.isfinite(event.start) or event.start < 0:
            raise ValueError(f"Invalid start time: {event}")
        if event.end is not None and (not math.isfinite(event.end) or event.end <= event.start):
            raise ValueError(f"Invalid visit: {event}")
    print(f"Entry tolerance: +/-{tolerance:g} s")
    report("Entries", refs, detected, tolerance)
    report("Visits", stays, observed, tolerance)
    print(f"Mean dwell: manual {average(stays)}, edge {average(observed)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manual", type=Path)
    parser.add_argument("entries", type=Path)
    parser.add_argument("visits", type=Path)
    parser.add_argument("--tolerance", type=float, default=1.0, help="entry tolerance in seconds")
    args = parser.parse_args()
    try:
        compare(args.manual, args.entries, args.visits, args.tolerance)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
