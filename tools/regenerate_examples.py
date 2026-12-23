"""Regenerate every committed output listed in examples/commands.json.

Run from the repository root:

    python tools/regenerate_examples.py

Each entry is one CLI invocation and the file its output is committed to.
The golden test (tests/test_golden.py) runs the same list and fails if a
committed file differs from what the CLI prints.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from drillkit.cli import main  # noqa: E402


def run() -> int:
    commands = json.loads((ROOT / "examples" / "commands.json").read_text(encoding="utf-8"))
    failures = 0
    for entry in commands:
        code = main(entry["args"] + ["--output", str(ROOT / entry["output"])])
        status = "ok" if code == entry["exit"] else f"UNEXPECTED EXIT {code} (expected {entry['exit']})"
        failures += code != entry["exit"]
        print(f"{status:>4}  {entry['output']}")
        if entry.get("copy_to"):
            shutil.copyfile(ROOT / entry["output"], ROOT / entry["copy_to"])
            print(f"  ok  {entry['copy_to']} (copy)")
    return 1 if failures else 0


if __name__ == "__main__":
    os.chdir(ROOT)
    sys.exit(run())
