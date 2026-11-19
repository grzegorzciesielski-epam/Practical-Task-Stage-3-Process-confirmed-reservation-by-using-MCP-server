"""Confirmed-reservation file format and writer (shared by the MCP server and the direct fallback).

Each line is `Name | Car Number | Reservation Period | Approval Time`. Fields are validated so that
a caller can never inject a separator or a newline and forge extra lines in the file.
"""
import re
import threading
from pathlib import Path

SEPARATOR = " | "
MAX_FIELD_LEN = 120
_FORBIDDEN = re.compile(r"[|\x00-\x1f\x7f]")  # the separator and all control characters (incl. \n, \r)
_lock = threading.Lock()


def clean_field(label: str, value: str) -> str:
    value = str(value).strip()
    if not value:
        raise ValueError(f"{label} must not be empty")
    if len(value) > MAX_FIELD_LEN:
        raise ValueError(f"{label} is too long (max {MAX_FIELD_LEN} characters)")
    if _FORBIDDEN.search(value):
        raise ValueError(f"{label} contains forbidden characters ('|' or control characters)")
    return value


def format_line(name: str, car_number: str, period: str, approved_at: str) -> str:
    return SEPARATOR.join([clean_field("name", name), clean_field("car_number", car_number),
                           clean_field("period", period), clean_field("approval_time", approved_at)])


def append_line(path: Path, line: str) -> None:
    """Append one line (single write, guarded by a lock so concurrent calls never interleave)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock, path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(line + "\n")


def record(path: Path, name: str, car_number: str, period: str, approved_at: str) -> str:
    line = format_line(name, car_number, period, approved_at)
    append_line(path, line)
    return line
