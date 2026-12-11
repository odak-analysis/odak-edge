from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from analysis.aggregates import HourlyTotals
from analysis.dwell import AisleVisit
from analysis.entries import EntryEvent

IST = ZoneInfo("Europe/Istanbul")


def at(hour, minute, second=0, day=5):
    return datetime(2026, 12, day, hour, minute, second, tzinfo=IST)


def entry(date, hour, count):
    return {"date": date, "hour": hour, "entry_count": count}


def aisle(date, hour, aisle_id, visits, seconds):
    return {"date": date, "hour": hour, "aisle_id": aisle_id,
            "visit_count": visits, "total_dwell_seconds": seconds}


def test_quiet_hours_in_the_span_get_zero_records():
    totals = HourlyTotals(IST, ["a1", "a2"])
    totals.observe(at(10, 58))
    totals.observe(at(12, 1))
    assert totals.records() == (
        [entry("2026-12-05", h, 0) for h in (10, 11, 12)]
        + [aisle("2026-12-05", h, a, 0, 0) for h in (10, 11, 12) for a in ("a1", "a2")]
    )


def test_entry_goes_to_the_crossing_hour_and_visit_to_the_ending_hour():
    totals = HourlyTotals(IST, ["a1"])
    totals.observe(at(10, 58))
    totals.observe(at(11, 4))
    totals.add_entries([EntryEvent(at(10, 59))])
    totals.add_visits([AisleVisit("a1", at(11, 3), 300.0)])
    records = totals.records()
    assert entry("2026-12-05", 10, 1) in records
    assert entry("2026-12-05", 11, 0) in records
    assert aisle("2026-12-05", 10, "a1", 0, 0) in records
    assert aisle("2026-12-05", 11, "a1", 1, 300.0) in records


def test_records_are_running_totals_not_differences():
    totals = HourlyTotals(IST, ["a1"])
    totals.observe(at(10, 0))
    totals.add_entries([EntryEvent(at(10, 1))])
    totals.add_visits([AisleVisit("a1", at(10, 2), 5.0)])
    assert entry("2026-12-05", 10, 1) in totals.records()
    totals.observe(at(10, 10))
    totals.add_entries([EntryEvent(at(10, 11))])
    totals.add_visits([AisleVisit("a1", at(10, 12), 7.5)])
    records = totals.records()
    assert entry("2026-12-05", 10, 2) in records
    assert aisle("2026-12-05", 10, "a1", 2, 12.5) in records
    assert (totals.entry_total, totals.visit_total) == (2, 2)


def test_hours_are_store_local_even_for_utc_input():
    totals = HourlyTotals(IST, [])
    totals.observe(datetime(2026, 12, 5, 7, 30, tzinfo=timezone.utc))
    assert totals.records() == [entry("2026-12-05", 10, 0)]


def test_crossing_midnight_moves_to_the_next_date():
    totals = HourlyTotals(IST, [])
    totals.observe(at(23, 59))
    totals.observe(at(0, 1, day=6))
    assert totals.records() == [entry("2026-12-05", 23, 0), entry("2026-12-06", 0, 0)]


def test_each_key_appears_once():
    totals = HourlyTotals(IST, ["a1", "a2"])
    totals.observe(at(10, 0))
    totals.observe(at(11, 59))
    totals.add_entries([EntryEvent(at(10, 5)) for _ in range(4)])
    totals.add_visits([AisleVisit("a1", at(10, 6), 1.0), AisleVisit("a1", at(10, 7), 2.0)])
    records = totals.records()
    keys = [(r["date"], r["hour"], r.get("aisle_id")) for r in records]
    assert len(keys) == len(set(keys)) == 2 * (1 + 2)


def test_naive_time_is_rejected():
    with pytest.raises(ValueError):
        HourlyTotals(IST, []).observe(datetime(2026, 12, 5, 10))


def test_no_observation_gives_no_records():
    assert HourlyTotals(IST, ["a1"]).records() == []


def test_half_hour_time_zone_keeps_local_hours():
    kolkata = ZoneInfo("Asia/Kolkata")
    totals = HourlyTotals(kolkata, [])
    totals.observe(datetime(2026, 12, 5, 10, 15, tzinfo=kolkata))
    totals.observe(datetime(2026, 12, 5, 11, 45, tzinfo=kolkata))
    assert totals.records() == [entry("2026-12-05", 10, 0), entry("2026-12-05", 11, 0)]
