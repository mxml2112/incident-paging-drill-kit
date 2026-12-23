"""Shared helpers: input loading, time handling and the Finding record."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

SEVERITIES = ("P1", "P2", "P3", "P4")


class InputError(Exception):
    """The input cannot be used at all. The CLI maps this to exit code 2."""


class NoTimezone(ValueError):
    """A timestamp parsed correctly but does not state its UTC offset."""


@dataclass(frozen=True)
class Finding:
    """One problem found by a check, with a hint on how to fix it."""

    code: str
    level: str  # "error" blocks, "warning" does not
    message: str
    hint: str = ""
    field: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def load_json(path: str):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror}") from exc
    except json.JSONDecodeError as exc:
        raise InputError(f"{path} is not valid JSON: {exc.msg} (line {exc.lineno})") from exc


def parse_time(text) -> datetime:
    """Parse an ISO 8601 timestamp that states its UTC offset.

    Raises NoTimezone when the offset is missing and ValueError when the text
    is not a timestamp. A time without an offset is ambiguous during an
    incident that spans offices, so it is never guessed.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("empty timestamp")
    value = datetime.fromisoformat(text.strip())
    if value.tzinfo is None:
        raise NoTimezone(f"'{text}' does not state a UTC offset")
    return value


def as_minutes(delta: timedelta):
    """Minutes as an int when whole, otherwise rounded to one decimal."""
    value = round(delta.total_seconds() / 60, 1)
    return int(value) if value == int(value) else value


def fmt_time(value: datetime) -> str:
    """'2026-03-10 02:10 UTC+00:00' - the offset is always shown."""
    return f"{value.strftime('%Y-%m-%d %H:%M')} UTC{value.isoformat()[-6:]}"


def fmt_minutes(value) -> str:
    return "-" if value is None else f"{value} min"


def severity_rank(level: str) -> int:
    """0 for P1 ... 3 for P4. Lower rank is more severe."""
    return SEVERITIES.index(level)
