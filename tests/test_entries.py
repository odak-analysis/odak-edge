import dataclasses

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
