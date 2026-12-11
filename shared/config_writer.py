"""Write setup drawings while retaining the other edge TOML settings."""
from __future__ import annotations

import stat
import tempfile
import tomllib
from pathlib import Path
from typing import Sequence

import tomlkit
from tomlkit.items import AoT, Array, InlineTable, Item, Table
from tomlkit.toml_document import TOMLDocument

from .config import AisleArea, CountingLine, site_config_from_mapping
from .geometry import Point


def _pixel_point(point: Point) -> list[int | float]:
    return [int(coordinate) if coordinate.is_integer() else coordinate for coordinate in point]


def _set_points(table: Table | InlineTable, key: str, points: Sequence[Point]) -> None:
    value = [_pixel_point(point) for point in points]
    if table.get(key) != value:
        table[key] = value


def _trailing_notes(row: Table) -> list[Item]:
    # TOMLKit stores comments before the next header at the end of this row.
    start = len(row.value.body)
    while start and row.value.body[start - 1][0] is None:
        start -= 1
    return [item for _, item in row.value.body[start:]]


def _keep_aisle_notes(document: TOMLDocument, notes: list[Item], has_rows: bool) -> TOMLDocument:
    updated = tomlkit.document()
    updated.parsing(True)  # retain the existing parts without adding table separators
    for key, item in document.body:
        if key is not None and key.key == "aisles":
            for note in notes:
                updated.append(None, note)
            if not has_rows:
                continue
        updated.append(key, item)
    return updated


def _update_aisles(document: TOMLDocument, aisles: Sequence[AisleArea]) -> TOMLDocument:
    remaining = {aisle.id: aisle for aisle in aisles}
    if len(remaining) != len(aisles):
        raise ValueError("aisle ids must be unique")
    if "aisles" not in document and not aisles:
        return document
    if "aisles" not in document:
        document["aisles"] = tomlkit.aot()
    rows = document["aisles"]
    if not isinstance(rows, (AoT, Array)):
        raise ValueError("aisles must be an array of tables")

    leading_notes = []
    for i in range(len(rows) - 1, -1, -1):
        row = rows[i]
        if not isinstance(row, (Table, InlineTable)) or "id" not in row:
            raise ValueError("each aisle must be a table with an id")
        area = remaining.pop(row["id"], None)
        if area is None:
            if isinstance(rows, AoT) and isinstance(row, Table):
                notes = _trailing_notes(row)
                if i:
                    for note in notes:
                        rows[i - 1].append(None, note)
                else:
                    leading_notes = notes
            del rows[i]
        else:
            _set_points(row, "polygon", area.polygon)

    make_row = tomlkit.inline_table if isinstance(rows, Array) else tomlkit.table
    for area in remaining.values():
        row = make_row()
        row["id"] = area.id
        row["coordinate_space"] = area.coordinate_space
        _set_points(row, "polygon", area.polygon)
        rows.append(row)
    if isinstance(rows, AoT) and (leading_notes or not rows):
        return _keep_aisle_notes(document, leading_notes, bool(rows))
    return document


def save_site_geometry(path: Path, entrance: CountingLine, aisles: Sequence[AisleArea]) -> None:
    """Save the drawn line and areas to an existing edge configuration."""
    path = path.resolve(strict=True)
    original = path.read_bytes()
    document = tomlkit.parse(original.decode("utf-8"))
    if "entrance" not in document:
        document["entrance"] = tomlkit.table()
    entry = document["entrance"]
    if not isinstance(entry, (Table, InlineTable)):
        raise ValueError("entrance must be a table")

    _set_points(entry, "line", entrance.line)
    inside = _pixel_point(entrance.inside)
    if entry.get("inside") != inside:
        entry["inside"] = inside
    document = _update_aisles(document, aisles)

    updated = tomlkit.dumps(document)
    site_config_from_mapping(tomllib.loads(updated))
    payload = updated.encode("utf-8")
    if b"\r\n" in original and b"\n" not in original.replace(b"\r\n", b""):
        payload = payload.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    if payload == original:
        return

    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
        temporary.chmod(stat.S_IMODE(path.stat().st_mode))
        if path.read_bytes() != original:
            raise ValueError("configuration changed while saving. Check the file and try again")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
