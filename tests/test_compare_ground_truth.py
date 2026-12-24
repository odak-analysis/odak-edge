import pytest

from tools.compare_ground_truth import Event, compare, manual_events, match


def test_simultaneous_entries_need_two_distinct_detections(tmp_path):
    manual = tmp_path / "manual.csv"
    manual.write_text(
        "id,type,start,end,note\n"
        "E16,entry,05:39,,together with P3\n"
        "E17,entry,05:39,,together with P1\n"
    )
    entries, _ = manual_events(manual)
    assert [entry.label for entry in entries] == ["E16", "E17"]
    detected = [Event(339.64), Event(339.88)]
    pairs = match(entries, detected, 1)
    assert set(pairs) == {0, 1}
    assert set(pairs.values()) == {0, 1}
    assert len(match(entries, detected[:1], 1)) == 1


def test_entry_conflicts_and_nearest():
    # Assigning the first detection to the nearest entry would lose the second pair.
    assert match([Event(1), Event(2)], [Event(1.9), Event(2.7)], 1) == {0: 0, 1: 1}
    assert match([Event(1), Event(2)], [Event(1.9)], 1) == {1: 0}
    assert match([Event(1)], [Event(2.1)], 1) == {}


def test_overlap_keeps_simultaneous_people_and_prefers_longer_overlap():
    visits = [Event(1, 9), Event(1, 5)]
    detected = [Event(2, 4), Event(1, 9), Event(9, 10), Event(1, 5)]
    assert match(visits, detected, 1) == {0: 1, 1: 3}
    assert match([Event(1, 9)], [Event(9, 10)], 1) == {}


def test_csv_report(tmp_path, capsys):
    manual = tmp_path / "manual.csv"
    manual.write_text(
        "id,type,start,end,note\n"
        "E1,entry,01:00,,quick re-entry after exit\n"
        "E2,entry,01:10,,\n"
        "PB1,pass_by,01:12,,\n"
        "V1,aisle_visit,01:15,01:20,\n"
    )
    entries = tmp_path / "entries.csv"
    entries.write_text("start_s\n61\n72\n")
    visits = tmp_path / "visits.csv"
    visits.write_text("aisle_id,start_s,end_s,duration_s\na,75,78,3\na,78,79,1\n")
    compare(manual, entries, visits)
    output = capsys.readouterr().out
    assert "matched E1 60.000 -> 61.000" in output
    assert "missed E2 70.000" in output
    assert "extra 72.000" in output
    assert "Quick re-entries: 1/1" in output
    assert "matched V1 75.000-80.000 -> 75.000-78.000" in output
    assert "extra 78.000-79.000" in output
    assert "manual 5.000 s, edge 2.000 s" in output
    assert "PB1" not in output
    compare(manual, entries, visits, 2)
    assert "Entries: 2 matched" in capsys.readouterr().out
    with pytest.raises(ValueError, match="tolerance"):
        compare(manual, entries, visits, 0.5)


def test_header_only_exports(tmp_path, capsys):
    manual = tmp_path / "manual.csv"
    manual.write_text("id,type,start,end,note\nE1,entry,01:00,,\n")
    entries = tmp_path / "entries.csv"
    entries.write_text("start_s\n")
    visits = tmp_path / "visits.csv"
    visits.write_text("aisle_id,start_s,end_s,duration_s\n")
    compare(manual, entries, visits)
    output = capsys.readouterr().out
    assert "missed E1" in output
    assert "Mean dwell: manual n/a, edge n/a" in output


@pytest.mark.parametrize(
    ("rows", "error"),
    [
        ("a,75,78,1\n", "duration"),
        ("a,75,78,3\nb,79,80,1\n", "single aisle"),
        ("a,78,75,-3\n", "Invalid visit"),
    ],
)
def test_invalid_visit_exports(tmp_path, rows, error):
    manual = tmp_path / "manual.csv"
    manual.write_text("id,type,start,end,note\n")
    entries = tmp_path / "entries.csv"
    entries.write_text("start_s\n")
    visits = tmp_path / "visits.csv"
    visits.write_text("aisle_id,start_s,end_s,duration_s\n" + rows)
    with pytest.raises(ValueError, match=error):
        compare(manual, entries, visits)
