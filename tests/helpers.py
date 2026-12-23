"""Shared fixtures for the tests. Importing this module makes 'drillkit' importable."""

from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from drillkit.cli import main  # noqa: E402

ALL_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WEEKDAYS = ALL_DAYS[:5]


def example(relative: str):
    """Load a JSON file from examples/ (a fresh copy each time)."""
    return json.loads((ROOT / "examples" / relative).read_text(encoding="utf-8"))


def read(relative: str) -> str:
    """Read a repository text file with newlines normalised."""
    return (ROOT / relative).read_text(encoding="utf-8").replace("\r\n", "\n")


def run_cli(args):
    """Run the CLI in-process from the repository root. Returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    previous = os.getcwd()
    os.chdir(ROOT)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([str(a) for a in args])
    finally:
        os.chdir(previous)
    return code, out.getvalue(), err.getvalue()


def rotation(*shifts, offset="+00:00"):
    """A rotation from (days, start, end, person) tuples."""
    result = {"shifts": [{"days": d, "start": s, "end": e, "person": p} for d, s, e, p in shifts]}
    if offset is not None:
        result["utc_offset"] = offset
    return result


def always(person, offset="+00:00"):
    return rotation((ALL_DAYS, "00:00", "24:00", person), offset=offset)


def mini_policy():
    """A small valid policy with one team, two people and a manager. Lints clean."""
    return copy.deepcopy({
        "business_hours": {"utc_offset": "+00:00", "days": WEEKDAYS, "start": "08:00", "end": "18:00"},
        "severity_rules": {
            "P1": {"action": "page", "when": "always"},
            "P2": {"action": "page", "when": "business_hours", "otherwise": "notify"},
            "P3": {"action": "none"},
            "P4": {"action": "none"},
        },
        "targets": {"P1": {"declare_minutes": 10, "page_minutes": 15, "acknowledge_minutes": 5,
                           "first_update_minutes": 30, "update_cadence_minutes": 30}},
        "teams": {
            "core": {
                "rotations": {"primary": always("Linus V."), "secondary": always("Hobbes W.")},
                "escalation": [
                    {"step": "primary", "rotation": "primary", "ack_timeout_minutes": 5},
                    {"step": "secondary", "rotation": "secondary", "ack_timeout_minutes": 10},
                    {"step": "manager", "person": "Velma D.", "ack_timeout_minutes": 15},
                ],
            }
        },
    })
