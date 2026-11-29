from datetime import datetime

import pytest

from analysis.benchmark.timing import measure


def frames_costing(clk, n, decode_s):
    def make():
        for i in range(n):
            clk.advance(decode_s)
            yield i
    return make


def opener(clk, open_s, labels, decode_s=0.0):
    """A segment whose opening and seeking cost ``open_s`` seconds when it is opened."""
    def open_():
        clk.advance(open_s)
        return frames_costing_labels(clk, labels, decode_s)
    return open_


def frames_costing_labels(clk, labels, decode_s):
    for label in labels:
        clk.advance(decode_s)
        yield label


class ClosableFrames:
    def __init__(self, n):
        self.left = n
        self.closed = False

    def __iter__(self):
        return self

    def __next__(self):
        if self.left == 0:
            raise StopIteration
        self.left -= 1
        return self.left

    def close(self):
        self.closed = True


def test_frame_time_includes_reading_and_processing(fake_clock):
    m = measure([frames_costing(fake_clock, 3, 0.01)], lambda f: fake_clock.advance(0.04),
                min_seconds=0, clock=fake_clock)
    assert m.frame_seconds == pytest.approx([0.05, 0.05, 0.05])


def test_opening_and_seeking_each_segment_is_not_counted(fake_clock):
    segments = [opener(fake_clock, 0.3, "abc", 0.01), opener(fake_clock, 0.3, "def", 0.01)]
    m = measure(segments, lambda f: fake_clock.advance(0.04), min_seconds=0, clock=fake_clock)
    assert m.frame_seconds == pytest.approx([0.05] * 6)


def test_segments_are_read_in_order_every_pass(fake_clock):
    seen = []

    def process(label):
        seen.append(label)
        fake_clock.advance(1.0)
    measure([opener(fake_clock, 0, ["a0", "a1"]), opener(fake_clock, 0, ["b0"])], process,
            min_seconds=5, clock=fake_clock)
    assert seen == ["a0", "a1", "b0", "a0", "a1"]


def test_one_full_pass_even_when_min_seconds_is_zero(fake_clock):
    m = measure([frames_costing(fake_clock, 3, 0.0)], lambda f: fake_clock.advance(1.0),
                min_seconds=0, clock=fake_clock)
    assert (len(m.frame_seconds), m.passes) == (3, 1)


def test_loops_source_until_min_seconds(fake_clock):
    m = measure([frames_costing(fake_clock, 3, 0.0)], lambda f: fake_clock.advance(1.0),
                min_seconds=5, clock=fake_clock)
    assert (len(m.frame_seconds), m.passes) == (5, 2)


def test_min_seconds_counts_measured_frame_time_only(fake_clock):
    m = measure([opener(fake_clock, 100, "xyz")], lambda f: fake_clock.advance(1.0),
                min_seconds=5, clock=fake_clock)
    assert (len(m.frame_seconds), m.passes) == (5, 2)


def test_segment_is_closed_when_the_run_stops_early(fake_clock):
    opened = []

    def open_():
        opened.append(ClosableFrames(3))
        return opened[-1]
    measure([open_], lambda f: fake_clock.advance(1.0), min_seconds=4, clock=fake_clock)
    assert len(opened) == 2 and opened[1].left == 2 and all(f.closed for f in opened)


def test_empty_source_raises(fake_clock):
    with pytest.raises(ValueError, match="no frames"):
        measure([lambda: iter([])], lambda f: None, min_seconds=0, clock=fake_clock)


def test_empty_second_pass_raises(fake_clock):
    sources = iter([[1, 2], []])
    with pytest.raises(ValueError, match="no frames"):
        measure([lambda: iter(next(sources))], lambda f: fake_clock.advance(1.0),
                min_seconds=10, clock=fake_clock)


def test_records_wall_clock_window(fake_clock):
    stamps = iter([datetime(2026, 11, 28, 10, 0, 0), datetime(2026, 11, 28, 10, 10, 0)])
    m = measure([lambda: iter([1])], lambda f: None, min_seconds=0,
                clock=fake_clock, now=lambda: next(stamps))
    assert (m.started_at, m.ended_at) == (datetime(2026, 11, 28, 10, 0, 0),
                                          datetime(2026, 11, 28, 10, 10, 0))
