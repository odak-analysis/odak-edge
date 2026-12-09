import json
import socket
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import jsonschema
import pytest

from analysis.aggregates import HourlyTotals
from analysis.dwell import AisleVisit
from analysis.entries import EntryEvent
from analysis.sender import (AggregateSender, SendOutcome, ServerConfig, build_payload,
                             load_server_config, read_token, validate_payload)

TOKEN = "tok-3f9c-secret"
IST = ZoneInfo("Europe/Istanbul")
SENT_AT = datetime(2026, 12, 5, 11, 0, tzinfo=timezone.utc)
DETAIL = b'{"detail": "Send a valid edge token in the Authorization header."}'


def make_payload():
    totals = HourlyTotals(IST, ["a1"])
    totals.observe(datetime(2026, 12, 5, 10, 58, tzinfo=IST))
    totals.observe(datetime(2026, 12, 5, 11, 4, tzinfo=IST))
    totals.add_entries([EntryEvent(datetime(2026, 12, 5, 10, 59, tzinfo=IST))])
    totals.add_visits([AisleVisit("a1", datetime(2026, 12, 5, 11, 3, tzinfo=IST), 300.0)])
    return build_payload("store-01", totals, SENT_AT)


@pytest.mark.parametrize("url", [
    "https://odak.example.com/api/edge/aggregates",
    "http://localhost:8000/api/edge/aggregates",
    "http://127.0.0.1:8000/api/edge/aggregates",
    "http://[::1]:8000/api/edge/aggregates",
])
def test_allowed_server_urls(url):
    assert ServerConfig(url).url == url


@pytest.mark.parametrize("url", [
    "http://odak.example.com/api/edge/aggregates",
    "http://localhost.example.com/api/edge/aggregates",
    "http://127.0.0.1.nip.io/api/edge/aggregates",
    "ftp://localhost/x", "localhost:8000", "", 5,
])
def test_refused_server_urls(url):
    with pytest.raises(ValueError):
        ServerConfig(url)


@pytest.mark.parametrize("interval", [True, "60", 0, -5, float("inf"), float("nan")])
def test_bad_send_interval_is_refused(interval):
    with pytest.raises(ValueError):
        ServerConfig("https://odak.example.com/x", interval)


def test_server_table_is_read_and_bad_tables_refused(tmp_path):
    path = tmp_path / "edge.toml"
    path.write_text('[server]\nurl = "https://odak.example.com/x"\nsend_interval_seconds = 30\n')
    assert load_server_config(path) == ServerConfig("https://odak.example.com/x", 30.0)
    path.write_text('[server]\nurl = "https://odak.example.com/x"\n')
    assert load_server_config(path).send_interval_seconds == 60.0
    path.write_text('[server]\nurl = "https://odak.example.com/x"\ntoken = "abc"\n')
    with pytest.raises(ValueError):
        load_server_config(path)
    path.write_text('[store]\nid = "s"\n')
    with pytest.raises(ValueError, match="server"):
        load_server_config(path)
    path.write_text('[server]\nsend_interval_seconds = 30\n')
    with pytest.raises(ValueError, match="url"):
        load_server_config(path)


def test_token_comes_from_the_environment():
    assert read_token({"ODAK_EDGE_TOKEN": TOKEN}) == TOKEN
    for env in ({}, {"ODAK_EDGE_TOKEN": "  "}):
        with pytest.raises(ValueError, match="ODAK_EDGE_TOKEN"):
            read_token(env)


def test_payload_is_valid_and_has_no_track_data():
    payload = make_payload()
    validate_payload(payload)
    assert set(payload) == {"version", "store_id", "sent_at", "records"}
    assert payload["version"] == 1 and payload["sent_at"] == "2026-12-05T11:00:00+00:00"
    text = json.dumps(payload)
    for word in ("track", "box", "keypoint", "\"x\"", "\"y\""):
        assert word not in text


def test_invalid_payload_is_refused_by_the_schema():
    payload = make_payload()
    with_track = {**payload, "records": [{**payload["records"][0], "track_id": 7}]}
    with pytest.raises(jsonschema.ValidationError):
        validate_payload(with_track)
    bad_dwell = {**payload, "records": [{"date": "2026-12-05", "hour": 10, "aisle_id": "a1",
                                          "visit_count": 0, "total_dwell_seconds": 5}]}
    with pytest.raises(jsonschema.ValidationError):
        validate_payload(bad_dwell)
    with pytest.raises(jsonschema.ValidationError):
        validate_payload({**payload, "sent_at": "yesterday"})


def test_send_uses_bearer_token_and_json(aggregate_server):
    payload = make_payload()
    result = AggregateSender(aggregate_server.url, TOKEN).send(payload)
    assert result.outcome is SendOutcome.OK and result.status == 200
    headers, body = aggregate_server.received[0]
    assert headers["Authorization"] == f"Bearer {TOKEN}"
    assert headers["Content-Type"] == "application/json"
    assert body == payload


@pytest.mark.parametrize("status", [500, 503, 408, 429])
def test_transient_statuses(aggregate_server, status):
    aggregate_server.replies.append((status, b"", {}))
    result = AggregateSender(aggregate_server.url, TOKEN).send(make_payload())
    assert result.outcome is SendOutcome.TRANSIENT and result.status == status


@pytest.mark.parametrize("status", [400, 401, 403, 404, 413])
def test_permanent_statuses_keep_the_server_detail(aggregate_server, status):
    aggregate_server.replies.append((status, DETAIL, {}))
    result = AggregateSender(aggregate_server.url, TOKEN).send(make_payload())
    assert result.outcome is SendOutcome.PERMANENT and result.status == status
    assert "Send a valid edge token" in result.detail
    assert TOKEN not in result.detail


def test_redirect_is_not_followed(aggregate_server):
    aggregate_server.replies.append((302, b"", {"Location": aggregate_server.url + "/elsewhere"}))
    result = AggregateSender(aggregate_server.url, TOKEN).send(make_payload())
    assert result.outcome is SendOutcome.PERMANENT and result.status == 302
    assert len(aggregate_server.received) == 1


def test_non_json_error_body_does_not_crash(aggregate_server):
    aggregate_server.replies.append((502, b"<html>Bad gateway</html>", {}))
    assert AggregateSender(aggregate_server.url, TOKEN).send(make_payload()).outcome \
        is SendOutcome.TRANSIENT
    aggregate_server.replies.append((400, b"", {}))
    result = AggregateSender(aggregate_server.url, TOKEN).send(make_payload())
    assert result.outcome is SendOutcome.PERMANENT and result.detail


def test_connection_refused_is_transient():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    result = AggregateSender(f"http://127.0.0.1:{port}/x", TOKEN).send(make_payload())
    assert result.outcome is SendOutcome.TRANSIENT and result.status is None


def test_timeout_is_transient(aggregate_server):
    aggregate_server.delay = 1.0
    result = AggregateSender(aggregate_server.url, TOKEN, timeout=0.2).send(make_payload())
    assert result.outcome is SendOutcome.TRANSIENT and result.status is None


def _raw_server(reply: bytes):
    """A server that answers the first request with raw bytes, then closes the connection."""
    import threading
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)

    def serve():
        connection, _ = listener.accept()
        with connection:
            received = b""
            while b"\r\n\r\n" not in received:
                received += connection.recv(65536)
            head, _, body = received.partition(b"\r\n\r\n")
            length = int(next(line.split(b":")[1] for line in head.split(b"\r\n")
                              if line.lower().startswith(b"content-length")))
            while len(body) < length:  # read the whole request so the reply is not a reset
                body += connection.recv(65536)
            connection.sendall(reply)
        listener.close()

    threading.Thread(target=serve, daemon=True).start()
    return f"http://127.0.0.1:{listener.getsockname()[1]}/x"


@pytest.mark.parametrize("reply", [
    b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 500\r\n\r\n<html>",  # body cut short
    b"garbage\r\n\r\n",                                                # not HTTP at all
    b"",                                                                # closed without answer
])
def test_broken_answers_are_transient_not_exceptions(reply):
    result = AggregateSender(_raw_server(reply), TOKEN, timeout=2).send(make_payload())
    assert result.outcome is SendOutcome.TRANSIENT
