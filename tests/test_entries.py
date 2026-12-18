import csv
import dataclasses
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from analysis import print_entries
from analysis.entries import EntryCounter, EntryEvent
from analysis.tracking import TrackedPerson
from shared.config import CountingLine

# The line runs along y = 100 from x = 0 to 200; larger y is inside.
LINE = CountingLine(line=((0, 100), (200, 100)), inside=(100, 200), dead_band=5, confirm_frames=1)
# The same line with the default confirmation: a side counts after three observations in a row.
STEADY = CountingLine(line=((0, 100), (200, 100)), inside=(100, 200), dead_band=5)


def person(y, x=100, track_id=1):
    """A person whose foot point is (x, y)."""
    return TrackedPerson(track_id=track_id, box=(x - 10, y - 50, x + 10, y), score=0.9, keypoints=None)


def run(frames, counter=None):
    """Feed one list of people per frame; the time of a frame is its number."""
    counter = counter or EntryCounter(LINE)
    return [event for t, people in enumerate(frames) for event in counter.update(people, float(t))]


def walk(*ys, **kwargs):
    return [[person(y, **kwargs)] for y in ys]


def test_inward_crossing_counts_once():
    assert run(walk(80, 95, 110, 130)) == [EntryEvent(2.0)]


def test_outward_crossing_does_not_count():
    assert run(walk(130, 110, 95, 80)) == []


def test_jitter_near_line_counts_once():
    assert run(walk(80, 103, 98, 107, 96, 110, 120)) == [EntryEvent(3.0)]


def test_movement_inside_dead_band_does_not_count():
    assert run(walk(80, 103, 97, 104, 96)) == []


def test_reentry_counts_again():
    assert run(walk(80, 120, 80, 120)) == [EntryEvent(1.0), EntryEvent(3.0)]


def test_crossing_outside_segment_does_not_count():
    assert run(walk(80, 120, x=300)) == []


def test_track_first_seen_inside_does_not_count():
    assert run(walk(120, 130)) == []


def test_short_gap_keeps_state():
    frames = walk(80) + [[]] * 10 + walk(120)
    assert run(frames) == [EntryEvent(11.0)]


def test_state_kept_up_to_forget_after():
    frames = walk(80) + [[]] * 2 + walk(120)
    assert run(frames, EntryCounter(LINE, forget_after=3)) == [EntryEvent(3.0)]


def test_state_forgotten_after_forget_after():
    counter = EntryCounter(LINE, forget_after=3)
    assert run(walk(80) + [[]] * 4, counter) == []
    assert counter.tracks_in_memory == 0
    assert counter.update([person(120)], 5.0) == []


def test_two_people_same_frame():
    frames = [[person(80, x=50, track_id=1), person(80, x=150, track_id=2)],
              [person(120, x=50, track_id=1), person(120, x=150, track_id=2)]]
    assert run(frames) == [EntryEvent(1.0), EntryEvent(1.0)]


def test_output_has_no_track_number():
    assert tuple(f.name for f in dataclasses.fields(EntryEvent)) == ("time",)
    events = run(walk(80, 120, track_id=4242))
    assert len(events) == 1
    assert "4242" not in repr(events)


def steady(*ys):
    return run(walk(*ys), EntryCounter(STEADY))


def test_one_frame_spike_during_outward_walk_does_not_count():
    assert steady(80, 80, 80, 116, 80, 70, 60) == []


def test_standing_on_the_line_with_short_spikes_counts_nothing():
    assert steady(80, 80, 80, 103, 89, 103, 112, 104, 89, 103, 112, 113, 101, 88, 112) == []


def test_sustained_crossing_has_the_time_of_the_first_inner_frame():
    assert steady(80, 80, 80, 110, 115, 120, 125) == [EntryEvent(3.0)]


def test_a_frame_in_the_dead_band_restarts_the_confirmation():
    assert steady(80, 80, 80, 110, 110, 100, 110, 110) == []


def test_short_outside_dip_does_not_allow_a_second_count():
    assert steady(80, 80, 80, 120, 120, 120, 80, 120, 120, 120) == [EntryEvent(3.0)]


@pytest.mark.parametrize("crosses", [True, False], ids=["entries", "empty"])
def test_print_entries_csv(crosses, tiny_clip, tmp_path, monkeypatch, capsys):
    def open_pipeline(config, runtime):
        ys = (80, 120, 80, 120) if crosses else (80,) * 4
        observations = iter(walk(*ys, track_id=4242))
        tracker = SimpleNamespace(max_age=20, min_hits=1)
        return nullcontext(SimpleNamespace(
            config=SimpleNamespace(tracker=tracker),
            process=lambda frame: next(observations),
        ))

    monkeypatch.setattr(print_entries, "open_pipeline", open_pipeline)
    monkeypatch.setattr(print_entries, "load_site_config", lambda path: SimpleNamespace(entrance=LINE))
    output = tmp_path / "entry events.csv"
    args = ["--config", "edge.toml", "--input", str(tiny_clip),
            "--start-seconds", "1", "--end-seconds", "1.4"]

    before = set(tmp_path.iterdir())
    assert print_entries.main(args) == 0
    terminal = capsys.readouterr()
    assert terminal.err == ""
    expected = ["entry at 00:01.1", "entry at 00:01.3", "2 entries in 4 frames"]
    assert terminal.out.splitlines() == (expected if crosses else ["0 entries in 4 frames"])
    assert set(tmp_path.iterdir()) == before

    assert print_entries.main([*args, "--csv", str(output)]) == 0
    assert capsys.readouterr() == terminal
    assert set(tmp_path.iterdir()) == before | {output}
    with output.open(encoding="utf-8", newline="") as result:
        # Checking entire rows also rules out tracking IDs and frame data.
        assert list(csv.reader(result)) == [["start_s"]] + ([["1.1"], ["1.3"]] if crosses else [])
