"""Process a recorded video without a window and send hourly totals to the server (ODK-53).

Exit codes: 0 finished, 1 processing error or last send failed, 2 start-up error,
3 the server refused a payload for good, 130 interrupted with Ctrl-C.
"""
from __future__ import annotations

import argparse
import logging
import math
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from shared.config import load_site_config

from .aggregates import HourlyTotals
from .benchmark.clip import open_segment, read_clip_info
from .dwell import AisleDwellCounter
from .entries import EntryCounter
from .pipeline import RUNTIMES, open_pipeline
from .sender import (AggregateSender, SendOutcome, build_payload, load_server_config,
                     read_token)

logger = logging.getLogger("analysis.run")
_clock = time.monotonic
_utc_now = lambda: datetime.now(timezone.utc)  # noqa: E731 - tests replace it

EXIT_OK, EXIT_FAILED, EXIT_START_UP, EXIT_REFUSED, EXIT_INTERRUPTED = 0, 1, 2, 3, 130


def _start_time(text: str) -> datetime:
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not an ISO date and time: {text!r}") from None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m analysis.run", description=__doc__)
    parser.add_argument("--config", required=True, type=Path, help="edge TOML")
    parser.add_argument("--input", required=True, type=Path, help="video file to process")
    parser.add_argument("--start-time", required=True, type=_start_time,
                        help="when the video started, e.g. 2026-12-05T14:30:00 (store time "
                             "unless it carries an offset)")
    parser.add_argument("--runtime", choices=RUNTIMES, default="cpu", help="detector runtime")
    return parser


class _Sends:
    """Sends the running totals and keeps the count for the summary."""

    def __init__(self, store_id: str, totals: HourlyTotals, sender: AggregateSender,
                 token: str) -> None:
        self._store_id, self._totals, self._sender, self._token = store_id, totals, sender, token
        self.ok = self.total = 0

    def send(self):
        payload = build_payload(self._store_id, self._totals, _utc_now())
        result = self._sender.send(payload)
        self.total += 1
        if result.outcome is SendOutcome.OK:
            self.ok += 1
        else:
            detail = result.detail.replace(self._token, "***")
            logger.error("send failed (%s): %s %s", result.outcome.value,
                         result.status if result.status is not None else "no answer", detail)
        return result


def _run(args: argparse.Namespace) -> int:
    site = load_site_config(args.config)
    if site.time_zone is None:
        raise ValueError("set time_zone in the [store] table, for example "
                         'time_zone = "Europe/Istanbul"')
    zone = ZoneInfo(site.time_zone)
    server = load_server_config(args.config)
    token = read_token(os.environ)
    info = read_clip_info(args.input)
    if not math.isfinite(info.fps) or info.fps <= 0:
        raise ValueError(f"invalid frame rate for {args.input}")
    start = args.start_time
    # Frame times are start + elapsed seconds on the UTC timeline, so a clock change in the
    # store's zone cannot shift them; HourlyTotals turns them into store-local hours.
    start = (start.replace(tzinfo=zone) if start.tzinfo is None else start).astimezone(timezone.utc)

    totals = HourlyTotals(zone, [aisle.id for aisle in site.aisles])
    sends = _Sends(site.store_id, totals, AggregateSender(server.url, token), token)
    frames = 0
    interrupted = failed = refused = last_transient = False
    with open_pipeline(args.config, args.runtime) as pipeline:
        tracker = pipeline.config.tracker
        entry_counter = EntryCounter(site.entrance, forget_after=tracker.max_age + tracker.min_hits)
        dwell_counter = AisleDwellCounter(site)
        segment = open_segment(args.input, 0.0, None)
        last_send = _clock()
        try:
            for frame in segment:
                at = start + timedelta(seconds=frames / info.fps)
                people = pipeline.process(frame)
                totals.observe(at)
                totals.add_entries(entry_counter.update(people, at))
                totals.add_visits(dwell_counter.update(people, at))
                frames += 1
                if _clock() - last_send >= server.send_interval_seconds:
                    last_send = _clock()
                    if sends.send().outcome is SendOutcome.PERMANENT:
                        refused = True
                        break
            if not refused:  # nothing more is sent, so do not count visits closed after the stop
                totals.add_visits(dwell_counter.finish())
        except KeyboardInterrupt:
            interrupted = True
        except Exception as error:  # noqa: BLE001 - reported, then what was measured is sent
            logger.error("run stopped: %s: %s", type(error).__name__, error)
            failed = True
        finally:
            segment.close()
        if (interrupted or failed) and not refused:
            totals.add_visits(dwell_counter.finish())
        if not frames and not (interrupted or failed):
            raise ValueError(f"no frame to read from {args.input}")
        if frames and not refused:
            result = sends.send()
            refused = result.outcome is SendOutcome.PERMANENT
            last_transient = result.outcome is SendOutcome.TRANSIENT
    print(f"frames {frames}, entries {totals.entry_total}, aisle visits {totals.visit_total}, "
          f"sends {sends.ok}/{sends.total}")
    if refused:
        return EXIT_REFUSED
    if interrupted:
        return EXIT_INTERRUPTED
    return EXIT_FAILED if failed or last_transient else EXIT_OK


def main(argv: list[str] | None = None) -> int:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    package_logger = logging.getLogger("analysis")
    package_logger.addHandler(handler)
    package_logger.setLevel(logging.INFO)
    try:
        return _run(_parser().parse_args(argv))
    except (ValueError, FileNotFoundError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_START_UP
    finally:
        package_logger.removeHandler(handler)


if __name__ == "__main__":
    sys.exit(main())
