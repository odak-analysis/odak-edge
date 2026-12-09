"""Hourly totals of entries and aisle visits in store local time (ODK-53).

Follows the aggregate data format v1 (ODK-51): an entry counts in the hour in which
the line was crossed, an aisle visit in the hour in which it ended. Each record is a
running total; the server replaces what it stored for the same key.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Iterable, Sequence
from zoneinfo import ZoneInfo

from .dwell import AisleVisit
from .entries import EntryEvent

HourKey = tuple[str, int]  # (store-local date as YYYY-MM-DD, hour 0-23)


class HourlyTotals:
    """Totals in memory. Every time must carry a time zone."""

    def __init__(self, time_zone: ZoneInfo, aisle_ids: Sequence[str]) -> None:
        self._zone = time_zone
        self._aisle_ids = tuple(aisle_ids)
        self._first: datetime | None = None
        self._last: datetime | None = None
        self._entries: defaultdict[HourKey, int] = defaultdict(int)
        self._visits: defaultdict[tuple[HourKey, str], int] = defaultdict(int)
        self._seconds: defaultdict[tuple[HourKey, str], float] = defaultdict(float)
        self.entry_total = 0
        self.visit_total = 0

    def observe(self, time: datetime) -> None:
        """Widen the measured span; call once per processed frame."""
        local = self._local(time)
        if self._first is None:
            self._first = local
        self._last = local

    def add_entries(self, events: Iterable[EntryEvent]) -> None:
        for event in events:
            self._entries[self._key(event.time)] += 1
            self.entry_total += 1

    def add_visits(self, visits: Iterable[AisleVisit]) -> None:
        for visit in visits:
            slot = (self._key(visit.ended_at), visit.aisle_id)
            self._visits[slot] += 1
            self._seconds[slot] += visit.duration_seconds
            self.visit_total += 1

    def records(self) -> list[dict]:
        """One entry record per measured hour, then one record per aisle and hour."""
        keys = set(self._span_keys()) | set(self._entries) | {slot[0] for slot in self._visits}
        hours = sorted(keys)
        records: list[dict] = [
            {"date": date, "hour": hour, "entry_count": self._entries.get((date, hour), 0)}
            for date, hour in hours
        ]
        for date, hour in hours:
            for aisle_id in self._aisle_ids:
                slot = ((date, hour), aisle_id)
                visits = self._visits.get(slot, 0)
                records.append({"date": date, "hour": hour, "aisle_id": aisle_id,
                                "visit_count": visits,
                                "total_dwell_seconds": self._seconds[slot] if visits else 0})
        return records

    def _local(self, time: datetime) -> datetime:
        if time.tzinfo is None:
            raise ValueError("frame times must carry a time zone")
        return time.astimezone(self._zone)

    def _key(self, time: datetime) -> HourKey:
        local = self._local(time)
        return local.date().isoformat(), local.hour

    def _span_keys(self) -> list[HourKey]:
        if self._first is None or self._last is None:
            return []
        # Step in UTC so that a daylight-saving change cannot skip or repeat an instant.
        step = self._first.replace(minute=0, second=0, microsecond=0)
        keys: list[HourKey] = []
        while step <= self._last:
            key = self._key(step)
            if key not in keys:
                keys.append(key)
            step = (step.astimezone(timezone.utc) + timedelta(hours=1)).astimezone(self._zone)
        return keys
