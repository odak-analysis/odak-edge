from pathlib import Path

import pytest

from analysis.pipeline import load_pipeline_config
from shared.config import CountingLine, load_site_config

EXAMPLE = Path(__file__).resolve().parents[2] / "config" / "edge.example.toml"

STORE = '[store]\nid = "store-01"\n'
ENTRANCE = "[entrance]\nline = [[0, 100], [200, 100]]\ninside = [100, 200]\n"


def write(tmp_path, text):
    path = tmp_path / "edge.toml"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize("inside_y, sign", [(15, 1), (5, -1)])
def test_signed_distance_positive_on_inside_side(inside_y, sign):
    line = CountingLine(line=((0, 10), (10, 10)), inside=(5, inside_y))
    assert line.signed_distance((5, 13)) == pytest.approx(3 * sign)
    assert line.signed_distance((5, 8)) == pytest.approx(-2 * sign)


@pytest.mark.parametrize("p, q, expected", [
    ((5, -1), (5, 1), True),
    ((10, -1), (10, 1), True),     # through an end point
    ((15, -1), (15, 1), False),    # beyond the segment
    ((5, 1), (5, 2), False),       # one side only
])
def test_crosses_segment(p, q, expected):
    line = CountingLine(line=((0, 0), (10, 0)), inside=(5, 5))
    assert line.crosses_segment(p, q) is expected


def test_load_site_config(tmp_path):
    site = load_site_config(write(tmp_path, STORE + ENTRANCE))
    assert site.store_id == "store-01"
    assert site.entrance.line == ((0.0, 100.0), (200.0, 100.0))
    assert site.entrance.inside == (100.0, 200.0)
    assert site.entrance.dead_band == 10.0
    assert site.entrance.confirm_frames == 3
    assert site.aisles == ()
    assert site.visit_gap_seconds == 1.5


def test_load_example_config():
    site = load_site_config(EXAMPLE)
    assert site.store_id == "store-01"
    assert len(site.entrance.line) == 2
    assert site.entrance.dead_band == 10.0
    assert site.aisles[0].id == "aisle-01"
    assert site.aisles[0].coordinate_space == "frame_pixels"
    assert site.visit_gap_seconds == 1.5


def test_pipeline_still_loads_example():
    load_pipeline_config(EXAMPLE)


def entrance(line="[[0, 100], [200, 100]]", inside="[100, 200]", extra=""):
    return f"[entrance]\nline = {line}\ninside = {inside}\n{extra}"


@pytest.mark.parametrize("text, message", [
    (ENTRANCE, "store"),
    ('[store]\nid = ""\n' + ENTRANCE, "store id"),
    ("[store]\nid = 7\n" + ENTRANCE, "store id"),
    ('[store]\nid = "s"\nname = "x"\n' + ENTRANCE, "unknown store"),
    (STORE, "entrance"),
    (STORE + "[entrance]\ninside = [1, 1]\n", "line is missing"),
    (STORE + "[entrance]\nline = [[0, 1], [2, 1]]\n", "inside is missing"),
    (STORE + entrance(line="[[0, 100]]"), "line"),
    (STORE + entrance(line="[[0, 100], [200, 100], [300, 100]]"), "line"),
    (STORE + entrance(line="[[5, 5], [5, 5]]"), "different"),
    (STORE + entrance(inside="[50, 100]"), "on the line"),
    (STORE + entrance(inside="[nan, 200]"), "inside"),
    (STORE + entrance(line="[[-1, 100], [200, 100]]"), "line"),
    (STORE + entrance(inside='["10", 200]'), "inside"),
    (STORE + entrance(inside="[true, 200]"), "inside"),
    (STORE + entrance(inside="[100]"), "inside"),
    (STORE + entrance(extra="dead_band = -1\n"), "dead_band"),
    (STORE + entrance(extra="dead_band = inf\n"), "dead_band"),
    (STORE + entrance(extra="confirm_frames = 0\n"), "confirm_frames"),
    (STORE + entrance(extra="confirm_frames = 1.5\n"), "confirm_frames"),
    (STORE + entrance(extra="confirm_frames = true\n"), "confirm_frames"),
    (STORE + entrance(extra='direction = "up"\n'), "unknown entrance"),
])
def test_rejects_bad_site_config(tmp_path, text, message):
    with pytest.raises(ValueError, match=message):
        load_site_config(write(tmp_path, text))


AISLE = '[[aisles]]\nid = "a1"\npolygon = [[0, 0], [40, 0], [20, 20]]\n'


def test_load_aisles_and_custom_tolerance(tmp_path):
    second = AISLE.replace('"a1"', '"a2"')
    settings = STORE + ENTRANCE + "[dwell]\nvisit_gap_seconds = 2.75\n" + AISLE + second
    site = load_site_config(write(tmp_path, settings))
    assert site.visit_gap_seconds == 2.75
    assert [aisle.id for aisle in site.aisles] == ["a1", "a2"]
    assert site.aisles[0].polygon == ((0.0, 0.0), (40.0, 0.0), (20.0, 20.0))


@pytest.mark.parametrize(("extra", "message"), [
    (AISLE + AISLE, "unique"),
    (AISLE.replace('"a1"', '" "'), "aisle id"),
    (AISLE.replace('id = "a1"\n', ""), "id is missing"),
    ('[[aisles]]\nid = "a1"\n', "polygon is missing"),
    (AISLE + 'coordinate_space = "floor_plan"\n', "coordinate_space"),
    (AISLE + "unknown = 1\n", "unknown"),
    (AISLE.replace("[40, 0]", "[nan, 0]"), "finite"),
    (AISLE.replace("[40, 0]", "[0, 0]"), "simple polygon"),
    (AISLE.replace("[20, 20]", "[20, 0]"), "simple polygon"),
    (AISLE.replace("[[0, 0], [40, 0], [20, 20]]", "[[0, 0], [40, 40], [0, 40], [20, 0]]"),
     "simple polygon"),
    ("[aisles]\n", "array"),
    ("[dwell]\nvisit_gap_seconds = -1\n", "visit_gap_seconds"),
    ("[dwell]\nvisit_gap_seconds = inf\n", "visit_gap_seconds"),
])
def test_rejects_bad_dwell_settings(tmp_path, extra, message):
    with pytest.raises(ValueError, match=message):
        load_site_config(write(tmp_path, STORE + ENTRANCE + extra))


def test_store_time_zone_is_read(tmp_path):
    text = '[store]\nid = "store-01"\ntime_zone = "Europe/Istanbul"\n' + ENTRANCE
    assert load_site_config(write(tmp_path, text)).time_zone == "Europe/Istanbul"


def test_store_time_zone_is_optional(tmp_path):
    assert load_site_config(write(tmp_path, STORE + ENTRANCE)).time_zone is None


@pytest.mark.parametrize("value", ['"Mars/Olympus"', '""', "3"])
def test_invalid_store_time_zone_is_rejected(tmp_path, value):
    text = f'[store]\nid = "store-01"\ntime_zone = {value}\n' + ENTRANCE
    with pytest.raises(ValueError, match="time zone"):
        load_site_config(write(tmp_path, text))


def test_example_config_has_time_zone():
    assert load_site_config(EXAMPLE).time_zone == "Europe/Istanbul"
