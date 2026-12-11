import logging
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from analysis import run
from analysis.benchmark.clip import ClipInfo
from analysis.sender import validate_payload
from analysis.tracking import TrackedPerson, TrackerConfig

TOKEN = "tok-3f9c-secret"
START = "2026-12-05T10:59:58"
SITE = """[store]
id = "store-01"
{time_zone}
[entrance]
line = [[0, 24], [64, 24]]
inside = [32, 40]
dead_band = 2
[dwell]
visit_gap_seconds = 0.2
[[aisles]]
id = "test-aisle"
polygon = [[10, 25], [55, 25], [55, 45], [10, 45]]
{server}
"""
SERVER = '[server]\nurl = "{url}"\nsend_interval_seconds = {interval}\n'
TIME_ZONE = 'time_zone = "Europe/Istanbul"'
# Frames 0-49 at 10 FPS. Inside the aisle on frames 3-19 (visit 1 ends at 2.0 s) and
# from frame 30 on (visit 2 stays open until the end). Two inward crossings: frames 3, 30.
ENTRIES, VISITS = 2, 2


class FakePipeline:
    def __init__(self, fail_at=None, error=KeyboardInterrupt):
        self.config = SimpleNamespace(tracker=TrackerConfig())
        self.frame = 0
        self.fail_at = fail_at
        self.error = error

    def process(self, frame):
        if self.frame == self.fail_at:
            raise self.error("onnx failed") if self.error is RuntimeError else self.error()
        inside = 3 <= self.frame < 20 or self.frame >= 30
        foot = 40 if inside else 10
        self.frame += 1
        return [TrackedPerson(4242, (22, foot - 8, 42, foot), score=0.9, keypoints=None)]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass


class Env:
    def __init__(self, tmp_path, monkeypatch, server):
        self.tmp_path, self.monkeypatch, self.server = tmp_path, monkeypatch, server
        self.opened = 0
        self.pipeline = FakePipeline
        monkeypatch.setenv("ODAK_EDGE_TOKEN", TOKEN)
        monkeypatch.chdir(tmp_path)
        ticks = iter(range(1, 10_000_000))
        monkeypatch.setattr(run, "_clock", lambda: float(next(ticks)))
        monkeypatch.setattr(run, "_utc_now", lambda: datetime(2026, 12, 5, 8, 0, tzinfo=timezone.utc))
        monkeypatch.setattr(run, "open_pipeline", self._open)

    def _open(self, config, runtime):
        self.opened += 1
        return self.pipeline()

    def config(self, *, interval=5, time_zone=TIME_ZONE, url=None, server=True):
        text = SITE.format(
            time_zone=time_zone,
            server=SERVER.format(url=url or self.server.url, interval=interval) if server else "")
        path = self.tmp_path / "edge.toml"
        path.write_text(text, encoding="utf-8")
        return str(path)

    def run(self, clip, *, start=START, **config):
        return run.main(["--config", self.config(**config), "--input", str(clip),
                         "--start-time", start])

    def payloads(self):
        return [body for _, body in self.server.received]


@pytest.fixture
def env(tmp_path, monkeypatch, aggregate_server):
    return Env(tmp_path, monkeypatch, aggregate_server)


def test_run_sends_running_totals_and_prints_only_the_summary(env, tiny_clip, capsys):
    assert env.run(tiny_clip) == 0
    # 10 interval sends (clock reads 1..50, interval 5) plus the final one
    assert capsys.readouterr().out.splitlines() == [
        f"frames 50, entries {ENTRIES}, aisle visits {VISITS}, sends 11/11"]
    bodies = env.payloads()
    assert len(bodies) == 11
    for body in bodies:
        validate_payload(body)
    final = bodies[-1]["records"]
    assert {r["hour"] for r in final} == {10, 11}
    assert sum(r.get("entry_count", 0) for r in final) == ENTRIES
    assert sum(r.get("visit_count", 0) for r in final) == VISITS
    assert [r["entry_count"] for r in final if "entry_count" in r] == [1, 1]
    last_headers = env.server.received[-1][0]
    assert last_headers["Authorization"] == f"Bearer {TOKEN}"
    previous = None
    for body in bodies:  # running totals: a key's entry count never decreases
        counts = {(r["date"], r["hour"]): r["entry_count"] for r in body["records"]
                  if "entry_count" in r}
        if previous:
            assert all(counts.get(key, 0) >= value for key, value in previous.items()
                       if key in counts)
        previous = counts


def test_no_file_is_created(env, tiny_clip):
    env.config()
    before = sorted(env.tmp_path.rglob("*"))
    assert env.run(tiny_clip) == 0
    assert sorted(env.tmp_path.rglob("*")) == before


def test_token_is_never_printed(env, tiny_clip, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    env.server.replies.append((401, ('{"detail": "bad token %s"}' % TOKEN).encode(), {}))
    assert env.run(tiny_clip) == 3
    seen = capsys.readouterr()
    assert TOKEN not in seen.out + seen.err + caplog.text
    assert "401" in seen.err


def test_start_time_with_offset_is_converted_to_store_time(env, tiny_clip):
    assert env.run(tiny_clip, start="2026-12-05T07:59:58Z") == 0
    assert {r["hour"] for r in env.payloads()[-1]["records"]} == {10, 11}
    assert {r["date"] for r in env.payloads()[-1]["records"]} == {"2026-12-05"}


def test_transient_error_is_retried_at_next_interval(env, tiny_clip, capsys):
    env.server.replies.append((503, b"", {}))
    assert env.run(tiny_clip) == 0
    assert capsys.readouterr().out.splitlines()[-1].endswith("sends 10/11")
    assert len(env.payloads()) == 11


def test_last_send_failing_gives_exit_1(env, tiny_clip):
    env.server.replies.append((503, b"", {}))
    assert env.run(tiny_clip, interval=1000) == 1
    assert len(env.payloads()) == 1


@pytest.mark.parametrize("status", [400, 401, 403])
def test_permanent_error_stops_the_run_with_exit_3(env, tiny_clip, capsys, status):
    env.server.replies.append((status, b'{"detail": "No."}', {}))
    assert env.run(tiny_clip) == 3
    assert len(env.payloads()) == 1
    seen = capsys.readouterr()
    assert str(status) in seen.err and "No." in seen.err
    # The visit still open at the stop is not closed: nothing after the refusal is sent.
    assert seen.out.splitlines() == ["frames 5, entries 0, aisle visits 0, sends 0/1"]


def test_redirect_stops_the_run_with_exit_3(env, tiny_clip):
    env.server.replies.append((302, b"", {"Location": env.server.url + "/elsewhere"}))
    assert env.run(tiny_clip) == 3
    assert len(env.payloads()) == 1


@pytest.mark.parametrize("change", ["no token", "no time zone", "plain http to remote",
                                    "no server table", "bad interval"])
def test_start_up_errors_give_exit_2_and_send_nothing(env, tiny_clip, change):
    options = {"no time zone": {"time_zone": ""},
               "plain http to remote": {"url": "http://odak.example.com/x"},
               "no server table": {"server": False},
               "bad interval": {"interval": 0}}.get(change, {})
    if change == "no token":
        env.monkeypatch.delenv("ODAK_EDGE_TOKEN")
    assert env.run(tiny_clip, **options) == 2
    assert env.server.received == [] and env.opened == 0


def test_invalid_frame_rate_gives_exit_2(env, tiny_clip):
    env.monkeypatch.setattr(run, "read_clip_info", lambda path: ClipInfo(64, 48, 0.0, 50))
    assert env.run(tiny_clip) == 2
    assert env.server.received == []


def test_bad_start_time_gives_exit_2(env, tiny_clip):
    with pytest.raises(SystemExit) as stop:
        env.run(tiny_clip, start="yesterday")
    assert stop.value.code == 2


def test_ctrl_c_sends_what_was_measured_and_exits_130(env, tiny_clip, capsys):
    env.pipeline = lambda: FakePipeline(fail_at=20)
    assert env.run(tiny_clip) == 130
    assert capsys.readouterr().out.splitlines() == ["frames 20, entries 1, aisle visits 1, sends 5/5"]
    validate_payload(env.payloads()[-1])
    assert sum(r.get("visit_count", 0) for r in env.payloads()[-1]["records"]) == 1


def test_pipeline_error_sends_what_was_measured_and_exits_1(env, tiny_clip, capsys):
    env.pipeline = lambda: FakePipeline(fail_at=20, error=RuntimeError)
    assert env.run(tiny_clip) == 1
    seen = capsys.readouterr()
    assert "onnx failed" in seen.err
    assert seen.out.startswith("frames 20,")
    assert sum(r.get("entry_count", 0) for r in env.payloads()[-1]["records"]) == 1


def test_permanent_error_wins_over_ctrl_c(env, tiny_clip):
    env.pipeline = lambda: FakePipeline(fail_at=30)
    env.server.replies.extend([(200, b"{}", {})] * 5 + [(403, b'{"detail": "No."}', {})])
    assert env.run(tiny_clip) == 3


def test_open_visit_is_closed_and_sent_at_the_end(env, tiny_clip):
    assert env.run(tiny_clip, interval=1000) == 0
    (body,) = env.payloads()
    assert sum(r.get("visit_count", 0) for r in body["records"]) == VISITS
    hour_11 = [r for r in body["records"] if r.get("aisle_id") and r["hour"] == 11][0]
    # visit 1 (1.7 s) ends exactly at 11:00:00 and the open visit 2 (1.9 s) is closed at the end
    assert hour_11["visit_count"] == 2
    assert hour_11["total_dwell_seconds"] == pytest.approx(3.6)


def test_frame_times_follow_real_elapsed_time_across_a_clock_change(env, tiny_clip):
    # Berlin goes back at 01:00 UTC. The clip starts 2 s before and runs 5 s: all of it
    # is the local hour 2 (02:59:58 CEST .. 02:00:03 CET), never hour 3.
    assert env.run(tiny_clip, start="2026-10-25T00:59:58Z",
                   time_zone='time_zone = "Europe/Berlin"') == 0
    assert {r["hour"] for r in env.payloads()[-1]["records"]} == {2}
