import re
import tomllib

import pytest

from shared.config import AisleArea, CountingLine, load_site_config, load_site_geometry
from shared.config_writer import save_site_geometry

CONFIG = """# Camera-specific configuration
[detector]
model_path = "model.onnx" # detector comment

[store]
id = "store-01" # assigned by server

[entrance] # entrance note
line = [[1, 2], [20, 2]] # walkway
inside = [9, 10] # inward side
dead_band = 6 # CPU trial
confirm_frames = 4 # keep this

[dwell]
visit_gap_seconds = 2.25 # visit tolerance

[[aisles]]
id = "aisle-a" # assigned aisle
coordinate_space = "frame_pixels"
polygon = [[20, 20], [40, 20], [40, 40]] # shelf boundary

# Keep the server note
[server]
url = "https://example.test" # outside drawing settings
"""

ENTRANCE = CountingLine(((5, 6), (50, 6)), (15, 20))
AISLE_A = AisleArea("aisle-a", ((24, 25), (53, 25), (50, 52), (22, 50)))
AISLE_B = AisleArea("aisle-b", ((3, 3), (15, 3), (15, 20), (3, 20)))


def test_save_and_reload_preserves_unrelated_settings_comments_and_order(tmp_path):
    path = tmp_path / "edge.toml"
    path.write_bytes(CONFIG.encode())
    original = tomllib.loads(CONFIG)

    save_site_geometry(path, ENTRANCE, (AISLE_A, AISLE_B))

    site = load_site_config(path)
    assert site.entrance == CountingLine(ENTRANCE.line, ENTRANCE.inside, dead_band=6, confirm_frames=4)
    assert site.aisles == (AISLE_A, AISLE_B)
    assert site.visit_gap_seconds == 2.25
    saved = path.read_text(encoding="utf-8")
    parsed = tomllib.loads(saved)

    for key in ("detector", "store", "dwell", "server"):
        assert parsed[key] == original[key]
    assert re.findall(r"(?m)^\[\[?[^\r\n]+\]\]?", saved) == [
        "[detector]", "[store]", "[entrance]", "[dwell]", "[[aisles]]", "[[aisles]]", "[server]"
    ]
    for comment in re.findall(r"#[^\n]+", CONFIG):
        assert comment in saved
    assert list(tmp_path.iterdir()) == [path]


def test_first_save_creates_geometry_for_a_site_without_an_entrance(tmp_path):
    path = tmp_path / "new.toml"
    path.write_text('[store]\nid = "start-store"\n', encoding="utf-8")
    assert load_site_geometry(path) == (None, ())

    save_site_geometry(path, ENTRANCE, (AISLE_A, AISLE_B))

    assert load_site_geometry(path) == (ENTRANCE, (AISLE_A, AISLE_B))
    assert load_site_config(path).store_id == "start-store"


def test_save_can_remove_last_aisle_without_losing_next_table_comment(tmp_path):
    path = tmp_path / "edge.toml"
    path.write_bytes(CONFIG.encode())

    save_site_geometry(path, ENTRANCE, ())

    assert load_site_config(path).aisles == ()
    assert '# Keep the server note\n[server]' in path.read_text(encoding="utf-8")


def test_removing_first_aisle_keeps_the_next_aisle_and_its_preceding_comment(tmp_path):
    path = tmp_path / "edge.toml"
    next_aisle = (
        '# Keep the second aisle note\n[[aisles]]\nid = "aisle-b"\n'
        'polygon = [[3, 3], [15, 3], [15, 20], [3, 20]]\n\n'
    )
    path.write_bytes(CONFIG.replace("# Keep the server note", next_aisle + "# Keep the server note").encode())

    save_site_geometry(path, ENTRANCE, (AISLE_B,))

    assert load_site_config(path).aisles == (AISLE_B,)
    assert "# Keep the second aisle note\n[[aisles]]" in path.read_text(encoding="utf-8")


def test_save_preserves_the_format_of_inline_aisles(tmp_path):
    path = tmp_path / "edge.toml"
    path.write_bytes((
        'aisles = [{id = "aisle-a", polygon = [[1, 1], [2, 1], [2, 2]]}] # inline\n'
        'entrance = {line = [[0, 10], [20, 10]], inside = [5, 20]} # entrance\n'
        '[store]\nid = "s"\n'
    ).encode())

    save_site_geometry(path, ENTRANCE, (AISLE_A, AISLE_B))

    assert load_site_geometry(path) == (ENTRANCE, (AISLE_A, AISLE_B))
    assert '# inline' in path.read_text(encoding="utf-8")


def test_invalid_save_keeps_original_bytes_and_leaves_no_temporary_file(tmp_path):
    path = tmp_path / "edge.toml"
    original = b"# missing store\n[detector]\nmodel_path = 'edge.onnx'\n"
    path.write_bytes(original)

    with pytest.raises(ValueError, match="store"):
        save_site_geometry(path, ENTRANCE, (AISLE_A,))

    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_saving_unchanged_geometry_preserves_exact_bytes(tmp_path):
    path = tmp_path / "edge.toml"
    original = CONFIG.replace("\n", "\r\n").encode()
    path.write_bytes(original)
    site = load_site_config(path)

    save_site_geometry(path, site.entrance, site.aisles)

    assert path.read_bytes() == original
