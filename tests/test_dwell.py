import csv
from contextlib import nullcontext
from dataclasses import fields
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from analysis import print_dwell
from analysis.dwell import AisleDwellCounter, AisleVisit
from analysis.tracking import TrackedPerson
from shared.config import AisleArea, CountingLine, SiteConfig

AISLE_A = AisleArea("a", ((0, 0), (20, 0), (20, 20), (0, 20)))
AISLE_B = AisleArea("b", ((30, 0), (50, 0), (50, 20), (30, 20)))
LINE = CountingLine(((0, 0), (20, 0)), inside=(2, 2))


def counter(*aisles, tolerance=1.5):
    return AisleDwellCounter(SiteConfig("s", LINE, aisles, visit_gap_seconds=tolerance))


def person(x, y=10, track_id=4242):
    return TrackedPerson(track_id, (x - 2, y - 8, x + 2, y), score=0.9, keypoints=None)


def test_enter_and_leave_end_is_the_first_observed_exit():
    dwell = counter(AISLE_A)
    assert dwell.update([person(25)], 9.0) == []
    assert dwell.update([person(10)], 10.0) == []
    assert dwell.update([person(10)], 15.0) == []
    assert dwell.update([person(25)], 16.0) == []
    assert dwell.update([person(25)], 17.0) == []
    assert dwell.update([person(25)], 17.5) == [AisleVisit("a", 16.0, 6.0)]
    assert dwell.finish() == []


@pytest.mark.parametrize("during_gap", [[], [person(25)]], ids=["lost", "outside"])
def test_short_gap_is_part_of_one_visit(during_gap):
    dwell = counter(AISLE_A)
    dwell.update([person(10)], 0.0)
    assert dwell.update(during_gap, 1.0) == []
    assert dwell.update([person(10)], 2.0) == []
    assert dwell.update([person(10)], 3.0) == []
    assert dwell.finish() == [AisleVisit("a", 3.0, 3.0)]


@pytest.mark.parametrize("return_at", [2.5, 3.0], ids=["at_tolerance", "after_tolerance"])
@pytest.mark.parametrize(("during_gap", "end"), [([], 0.5), ([person(25)], 1.0)],
                         ids=["lost", "outside"])
def test_return_to_same_aisle_after_gap_opens_new_visit(return_at, during_gap, end):
    dwell = counter(AISLE_A)
    dwell.update([person(10)], 0.0)
    dwell.update([person(10)], 0.5)
    dwell.update(during_gap, 1.0)
    assert dwell.update([person(10)], return_at) == [AisleVisit("a", end, end)]
    dwell.update([person(10)], 4.0)
    assert dwell.finish() == [AisleVisit("a", 4.0, 4.0 - return_at)]


def test_fractional_video_times_at_the_exact_tolerance_start_a_new_visit():
    dwell = counter(AISLE_A, tolerance=0.2)
    dwell.update([person(10)], 1.0)
    dwell.update([person(25)], 1.1)
    assert dwell.update([person(10)], 1.3) == [AisleVisit("a", 1.1, 1.1 - 1.0)]
    assert dwell.finish() == [AisleVisit("a", 1.3, 0.0)]


def test_long_tracking_loss_closes_during_empty_frames():
    dwell = counter(AISLE_A)
    dwell.update([person(10)], 0.0)
    dwell.update([person(10)], 0.5)
    dwell.update([], 1.0)
    assert dwell.update([], 2.5) == [AisleVisit("a", 0.5, 0.5)]
    assert dwell.finish() == []


def test_visits_are_independent_when_a_person_moves_between_aisles():
    dwell = counter(AISLE_A, AISLE_B)
    dwell.update([person(10)], 0.0)
    dwell.update([person(40)], 1.0)
    assert dwell.update([person(40)], 3.0) == [AisleVisit("a", 1.0, 1.0)]
    assert dwell.finish() == [AisleVisit("b", 3.0, 2.0)]


def test_new_track_number_starts_new_visit_even_during_a_short_gap():
    dwell = counter(AISLE_A)
    dwell.update([person(10)], 0.0)
    dwell.update([person(10)], 0.5)
    dwell.update([person(10, track_id=23)], 1.0)
    assert dwell.update([person(10, track_id=23)], 2.5) == [AisleVisit("a", 0.5, 0.5)]
    assert dwell.finish() == [AisleVisit("a", 2.5, 1.5)]


@pytest.mark.parametrize(("last_frame", "end"), [([person(10)], 2.0), ([], 1.0),
                                                ([person(25)], 2.0)])
def test_finish_closes_open_and_pending_visits_once(last_frame, end):
    dwell = counter(AISLE_A)
    dwell.update([person(10)], 0.0)
    dwell.update([person(10)], 1.0)
    dwell.update(last_frame, 2.0)
    assert dwell.finish() == [AisleVisit("a", end, end)]
    assert dwell.finish() == []


def test_datetimes_keep_the_supplied_end_time():
    dwell = counter(AISLE_A, tolerance=0.0)
    start = datetime(2026, 12, 6, 17, tzinfo=timezone(timedelta(hours=3)))
    end = start + timedelta(seconds=2.25)
    dwell.update([person(10)], start)
    assert dwell.update([person(25)], end) == [AisleVisit("a", end, 2.25)]


def test_output_has_only_aisle_id_end_time_and_duration():
    dwell = counter(AISLE_A)
    dwell.update([person(10)], 0.0)
    assert tuple(field.name for field in fields(AisleVisit)) == (
        "aisle_id", "ended_at", "duration_seconds"
    )
    assert "4242" not in repr(dwell.finish())


@pytest.mark.parametrize("has_visits", [True, False], ids=["visits", "empty"])
def test_print_dwell_csv(has_visits, tiny_clip, tmp_path, monkeypatch, capsys):
    def open_pipeline(config, runtime):
        xs = (25, 10, 25, 10, 10) if has_visits else (25,) * 5
        observations = iter([person(x)] for x in xs)
        return nullcontext(SimpleNamespace(process=lambda frame: next(observations)))

    site = SiteConfig("s", LINE, (AISLE_A,), visit_gap_seconds=0.0)
    monkeypatch.setattr(print_dwell, "open_pipeline", open_pipeline)
    monkeypatch.setattr(print_dwell, "load_site_config", lambda path: site)
    output = tmp_path / "aisle visits.csv"
    args = ["--config", "edge.toml", "--input", str(tiny_clip),
            "--start-seconds", "1", "--end-seconds", "1.5"]

    before = set(tmp_path.iterdir())
    assert print_dwell.main(args) == 0
    terminal = capsys.readouterr()
    assert terminal.err == ""
    expected = [
        "aisle a ended at 1.200 s, duration 0.100 s",
        "aisle a ended at 1.400 s, duration 0.100 s",
        "2 aisle visits in 5 frames",
    ]
    assert terminal.out.splitlines() == (expected if has_visits else ["0 aisle visits in 5 frames"])
    assert set(tmp_path.iterdir()) == before

    assert print_dwell.main([*args, "--csv", str(output)]) == 0
    assert capsys.readouterr() == terminal
    assert set(tmp_path.iterdir()) == before | {output}
    with output.open(encoding="utf-8", newline="") as result:
        header, *rows = csv.reader(result)
    assert header == ["aisle_id", "start_s", "end_s", "duration_s"]
    expected_rows = [(1.1, 1.2, 0.1), (1.3, 1.4, 0.1)] if has_visits else []
    assert len(rows) == len(expected_rows)
    # Checking every field also rules out tracking IDs and frame data.
    for (aisle_id, start, end, duration), expected_times in zip(rows, expected_rows):
        assert aisle_id == "a"
        assert (float(start), float(end), float(duration)) == pytest.approx(expected_times)
