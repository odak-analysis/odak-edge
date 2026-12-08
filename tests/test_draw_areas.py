import pytest

from setup_tool import draw_areas
from shared.config import AisleArea, CountingLine, load_site_config


def test_preview_projects_full_frame_edges_and_ignores_the_controls():
    scale = draw_areas.PreviewScale.fit(1920, 1080)
    assert (scale.width, scale.height) == (1100, 619)
    assert scale.original(0, 0) == (0, 0)
    assert scale.original(1099, 618) == (1919, 1079)
    assert scale.original(550, 309) == (960, 540)
    assert scale.display((960, 540)) == (550, 309)
    assert scale.original(1100, 0) is None
    assert scale.original(0, 619) is None
    assert scale.original(-1, 0) is None


def test_preview_also_scales_tall_video_without_leaving_its_frame():
    scale = draw_areas.PreviewScale.fit(1080, 1920)
    assert scale.height == 620
    assert scale.original(scale.width - 1, scale.height - 1) == (1079, 1919)
    assert scale.display((1079, 1919)) == (scale.width - 1, scale.height - 1)


def test_editor_keeps_original_entrance_when_drawing_is_invalid():
    entrance = CountingLine(((0, 5), (20, 5)), (10, 10))
    editor = draw_areas.Editor(entrance, {})
    editor.begin("entrance")
    editor.click((1, 5))
    editor.click((15, 5))
    with pytest.raises(ValueError, match="not be on the line"):
        editor.click((11, 5))
    assert editor.entrance is entrance
    editor.undo()
    editor.click((12, 15))
    assert editor.entrance.line == ((1, 5), (15, 5))
    assert editor.entrance.inside == (12, 15)


def test_editor_can_redraw_a_selected_aisle_and_remove_it():
    old = AisleArea("a", ((3, 3), (20, 3), (20, 20), (3, 20)))
    editor = draw_areas.Editor(None, {"a": old})
    editor.click((6, 9))
    assert editor.selected == "a"
    editor.begin("aisle", editor.selected)
    for point in ((3, 3), (15, 3), (15, 15), (3, 15)):
        editor.click(point)
    editor.finish_aisle("a")
    assert editor.aisles["a"].polygon[-2] == (15, 15)
    editor.delete_selected()
    assert editor.aisles == {}


def test_draw_command_saves_clicks_and_does_not_write_any_frames(tmp_path, tiny_clip, monkeypatch):
    path = tmp_path / "edge.toml"
    path.write_bytes(b'[store]\nid = "store-01" # keep\n')
    before = set(tmp_path.iterdir())
    actions = iter([
        (ord("e"), ()),
        (-1, ((4, 14), (60, 14), (30, 23))),
        (ord("a"), ()),
        (13, ((10, 25), (50, 25), (50, 44), (10, 44), (10, 50))),
        (ord("s"), ()),
        (ord("q"), ()),
    ])
    callbacks = []
    shown = []
    closed = []

    def wait_key(delay):
        if delay == 1:
            return -1
        key, clicks = next(actions)
        for x, y in clicks:
            callbacks[0](draw_areas.cv2.EVENT_LBUTTONDOWN, x, y, 0, None)
        return key

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(draw_areas.cv2, "namedWindow", lambda *args: None)
    monkeypatch.setattr(draw_areas.cv2, "setMouseCallback", lambda _, callback: callbacks.append(callback))
    monkeypatch.setattr(draw_areas.cv2, "imshow", lambda _, frame: shown.append(frame.shape))
    monkeypatch.setattr(draw_areas.cv2, "waitKey", wait_key)
    monkeypatch.setattr(draw_areas.cv2, "getWindowProperty", lambda *args: 1)
    monkeypatch.setattr(draw_areas.cv2, "destroyWindow", closed.append)
    monkeypatch.setattr("builtins.input", lambda _: "aisle-01")

    assert draw_areas.main(["--config", str(path), "--input", str(tiny_clip), "--at-seconds", "1.2"]) == 0
    site = load_site_config(path)
    assert site.entrance.line == ((4, 14), (60, 14))
    assert site.entrance.inside == (30, 23)
    assert site.aisles == (AisleArea("aisle-01", ((10, 25), (50, 25), (50, 44), (10, 44))),)
    assert shown and closed == [draw_areas.WINDOW]
    assert set(tmp_path.iterdir()) == before
    assert " # keep" in path.read_text(encoding="utf-8")
