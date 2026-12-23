"""Golden tests: every committed example output is exactly what the CLI prints.

The list of commands lives in examples/commands.json and is shared with
tools/regenerate_examples.py. If a test here fails after an intended change,
run that script and review the diff.
"""

import json
import unittest

import helpers
from helpers import ROOT, run_cli

COMMANDS = json.loads((ROOT / "examples" / "commands.json").read_text(encoding="utf-8"))


class Golden(unittest.TestCase):
    def test_committed_outputs_match_the_cli(self):
        for entry in COMMANDS:
            with self.subTest(output=entry["output"]):
                code, out, err = run_cli(entry["args"])
                self.assertEqual(code, entry["exit"], msg=err)
                self.assertEqual(out, helpers.read(entry["output"]),
                                 "output drifted; run: python tools/regenerate_examples.py")

    def test_copies_match_their_source(self):
        for entry in COMMANDS:
            if entry.get("copy_to"):
                with self.subTest(copy=entry["copy_to"]):
                    self.assertEqual(helpers.read(entry["copy_to"]), helpers.read(entry["output"]))

    def test_no_stray_files_in_the_output_folder(self):
        listed = {entry["output"] for entry in COMMANDS}
        on_disk = {path.relative_to(ROOT).as_posix() for path in (ROOT / "examples" / "output").iterdir()}
        self.assertEqual(on_disk, {path for path in listed if path.startswith("examples/output/")})

    def test_every_example_command_is_in_the_readme(self):
        readme = helpers.read("README.md")
        for entry in COMMANDS:
            with self.subTest(output=entry["output"]):
                self.assertIn("python -m drillkit " + " ".join(entry["args"]), readme)

    def test_every_example_input_is_used(self):
        used = {arg for entry in COMMANDS for arg in entry["args"] if arg.startswith("examples/")}
        inputs = {
            path.relative_to(ROOT).as_posix()
            for folder in ("examples", "examples/incidents", "examples/drills")
            for path in (ROOT / folder).glob("*.json")
        } - {"examples/commands.json"}
        self.assertEqual(inputs - used, set())


if __name__ == "__main__":
    unittest.main()
