import pytest

from parking_bot import reservation_log as rl


def test_format_line_matches_required_format():
    line = rl.format_line("John Smith", "WX 12345", "2026-12-01T09:00 - 2026-12-01T18:00", "2026-11-20T10:15:00")
    assert line == "John Smith | WX 12345 | 2026-12-01T09:00 - 2026-12-01T18:00 | 2026-11-20T10:15:00"


@pytest.mark.parametrize("bad", ["Evil | WX 1 | x | y", "Line1\nFake Name | AB 123", "tab\there", "nul\x00", "   ", ""])
def test_format_line_rejects_injection_and_empty_fields(bad):
    with pytest.raises(ValueError):
        rl.format_line(bad, "WX 12345", "period", "time")


def test_format_line_rejects_oversized_field():
    with pytest.raises(ValueError, match="too long"):
        rl.format_line("A" * (rl.MAX_FIELD_LEN + 1), "WX 12345", "period", "time")


def test_record_appends_and_keeps_previous_lines(tmp_path):
    path = tmp_path / "nested" / "reservations.txt"  # parent dir is created on demand
    rl.record(path, "John Smith", "WX 12345", "p1", "t1")
    rl.record(path, "Anna Nowak", "KR 9876", "p2", "t2")
    assert path.read_text(encoding="utf-8").splitlines() == ["John Smith | WX 12345 | p1 | t1",
                                                             "Anna Nowak | KR 9876 | p2 | t2"]


def test_invalid_record_writes_nothing(tmp_path):
    path = tmp_path / "r.txt"
    with pytest.raises(ValueError):
        rl.record(path, "John | Smith", "WX 12345", "p", "t")
    assert not path.exists()
