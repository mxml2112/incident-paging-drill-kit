import json
import tempfile
import unittest
from pathlib import Path

import helpers
from helpers import run_cli

INC = "examples/incidents/"
CRITERIA = ["--criteria", "examples/severity.json"]
POLICY = ["--policy", "examples/policy.json"]
DRILL = POLICY + CRITERIA


class ExitCodes(unittest.TestCase):
    def assert_exit(self, expected, *args):
        code, out, err = run_cli(args)
        self.assertEqual(code, expected, msg=f"{args}\nstdout: {out}\nstderr: {err}")
        return out, err

    # 0: nothing to act on
    def test_classify_decided_is_0(self):
        self.assert_exit(0, "classify", INC + "inc-001-ready.json", *CRITERIA)

    def test_ready_is_0(self):
        self.assert_exit(0, "ready", INC + "inc-001-ready.json", *POLICY)

    def test_ready_without_policy_is_0(self):
        self.assert_exit(0, "ready", INC + "inc-001-ready.json")

    def test_simulate_is_0(self):
        self.assert_exit(0, "simulate", *POLICY, "--severity", "P1", "--team", "platform",
                         "--at", "2026-03-10T02:30:00+00:00")

    def test_lint_clean_policy_is_0(self):
        self.assert_exit(0, "lint-policy", "examples/policy.json")

    def test_drill_that_passes_is_0(self):
        self.assert_exit(0, "drill", "examples/drills/drill-clean.json", *DRILL)

    def test_render_update_is_0(self):
        self.assert_exit(0, "render-update", INC + "inc-001-ready.json", "--stage", "initial")

    def test_help_is_0(self):
        self.assert_exit(0, "--help")

    # 1: findings
    def test_classify_undecided_is_1(self):
        out, _ = self.assert_exit(1, "classify", INC + "inc-003-ambiguous.json", *CRITERIA)
        self.assertIn("Cannot decide between P1 and P2 until 'workaround' is known.", out)

    def test_not_ready_is_1(self):
        out, _ = self.assert_exit(1, "ready", INC + "inc-002-not-ready.json", *POLICY)
        self.assertIn("NOT READY (10 errors, 1 warning)", out)

    def test_lint_findings_is_1(self):
        self.assert_exit(1, "lint-policy", "examples/policy-flawed.json")

    def test_drill_with_missed_targets_is_1(self):
        self.assert_exit(1, "drill", "examples/drills/drill-mistakes.json", *DRILL)

    def test_refused_update_is_1_and_explains_on_stderr(self):
        out, err = self.assert_exit(1, "render-update", INC + "inc-001-ready.json", "--stage", "resolved")
        self.assertEqual(out, "")
        self.assertIn("refused to render the update", err)
        self.assertIn("record status is 'investigating'", err)

    # 2: unusable input
    def test_missing_file_is_2(self):
        _, err = self.assert_exit(2, "classify", "no-such-file.json", *CRITERIA)
        self.assertIn("cannot read", err)

    def test_invalid_json_is_2(self):
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "broken.json"
            broken.write_text("{not json", encoding="utf-8")
            _, err = self.assert_exit(2, "lint-policy", broken)
            self.assertIn("not valid JSON", err)

    def test_record_that_is_not_an_object_is_2(self):
        with tempfile.TemporaryDirectory() as folder:
            wrong = Path(folder) / "list.json"
            wrong.write_text("[]", encoding="utf-8")
            self.assert_exit(2, "ready", wrong)
            self.assert_exit(2, "render-update", wrong, "--stage", "initial")

    def test_fact_outside_the_criteria_is_2(self):
        with tempfile.TemporaryDirectory() as folder:
            record = helpers.example("incidents/inc-001-ready.json")
            record["facts"]["impact"] = "catastrophic"
            path = Path(folder) / "record.json"
            path.write_text(json.dumps(record), encoding="utf-8")
            _, err = self.assert_exit(2, "classify", path, *CRITERIA)
            self.assertIn("allowed values", err)

    def test_unusable_policy_is_2(self):
        self.assert_exit(2, "lint-policy", "examples/severity.json")
        self.assert_exit(2, "ready", INC + "inc-001-ready.json", "--policy", "examples/severity.json")

    def test_simulate_with_unknown_team_or_bad_time_is_2(self):
        base = ["simulate", *POLICY, "--severity", "P1"]
        self.assert_exit(2, *base, "--team", "backend", "--at", "2026-03-10T02:30:00+00:00")
        self.assert_exit(2, *base, "--team", "platform", "--at", "2026-03-10T02:30:00")
        self.assert_exit(2, *base, "--team", "platform", "--at", "tonight")
        self.assert_exit(2, *base, "--team", "platform", "--at", "2026-03-10T02:30:00+00:00", "--ack-after", "-1")

    def test_unusable_drill_scenario_is_2(self):
        self.assert_exit(2, "drill", INC + "inc-001-ready.json", *DRILL)

    def test_bad_usage_is_2(self):
        self.assert_exit(2)
        self.assert_exit(2, "page-everyone")
        self.assert_exit(2, "classify", INC + "inc-001-ready.json")  # --criteria missing
        self.assert_exit(2, "simulate", *POLICY, "--severity", "P0", "--team", "platform", "--at", "x")
        self.assert_exit(2, "ready", INC + "inc-001-ready.json", "--format", "xml")


class Formats(unittest.TestCase):
    def test_json_output_parses_for_every_command(self):
        commands = [
            ["classify", INC + "inc-003-ambiguous.json", *CRITERIA],
            ["ready", INC + "inc-002-not-ready.json", *POLICY],
            ["simulate", *POLICY, "--severity", "P2", "--team", "integrations", "--at", "2026-03-14T21:40:00+00:00"],
            ["lint-policy", "examples/policy-flawed.json"],
            ["drill", "examples/drills/drill-mistakes.json", *DRILL],
            ["render-update", INC + "inc-001-ready.json", "--stage", "ongoing"],
            ["render-update", INC + "inc-001-ready.json", "--stage", "resolved"],
        ]
        for command in commands:
            with self.subTest(command=command[0]):
                _, out, _ = run_cli(command + ["--format", "json"])
                self.assertIsInstance(json.loads(out), dict)

    def test_json_fields(self):
        _, out, _ = run_cli(["classify", INC + "inc-003-ambiguous.json", *CRITERIA, "--format", "json"])
        data = json.loads(out)
        self.assertEqual((data["id"], data["proposed"], data["candidates"]), ("INC-0003", None, ["P1", "P2"]))
        _, out, _ = run_cli(["ready", INC + "inc-002-not-ready.json", *POLICY, "--format", "json"])
        data = json.loads(out)
        self.assertFalse(data["ready"])
        self.assertEqual(set(data["findings"][0]), {"code", "level", "message", "hint", "field"})
        _, out, _ = run_cli(["drill", "examples/drills/drill-mistakes.json", *DRILL, "--format", "json"])
        data = json.loads(out)
        self.assertEqual(data["summary"]["targets_met"], 1)
        self.assertEqual(len(data["fixes"]), 8)
        code, out, _ = run_cli(["render-update", INC + "inc-001-ready.json", "--stage", "resolved", "--format", "json"])
        self.assertEqual((code, json.loads(out)["rendered"]), (1, False))

    def test_markdown_output(self):
        _, out, _ = run_cli(["lint-policy", "examples/policy-flawed.json", "--format", "markdown"])
        self.assertTrue(out.startswith("# Paging policy lint\n"))
        self.assertIn("- **ERROR** `schedule-gap`", out)
        _, out, _ = run_cli(["simulate", *POLICY, "--severity", "P1", "--team", "platform",
                             "--at", "2026-03-10T02:30:00+00:00", "--format", "markdown"])
        self.assertIn("| +0 min | Tue 02:30 | page | primary | Hobbes W. |", out)

    def test_html_is_only_offered_for_drill_reports(self):
        code, out, _ = run_cli(["drill", "examples/drills/drill-clean.json", *DRILL, "--format", "html"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("<!DOCTYPE html>"))
        self.assertEqual(run_cli(["lint-policy", "examples/policy.json", "--format", "html"])[0], 2)

    def test_output_file_is_utf8_with_lf_line_endings(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "nested" / "ready.txt"
            code, out, _ = run_cli(["ready", INC + "inc-001-ready.json", *POLICY, "--output", target])
            self.assertEqual((code, out), (0, ""))
            data = target.read_bytes()
            self.assertNotIn(b"\r", data)
            self.assertTrue(data.decode("utf-8").startswith("Readiness check: INC-0001\n"))

    def test_custom_template_file(self):
        with tempfile.TemporaryDirectory() as folder:
            template = Path(folder) / "short.md"
            template.write_text("{{id}} is {{status}}\n", encoding="utf-8")
            code, out, _ = run_cli(["render-update", INC + "inc-001-ready.json", "--stage", "ongoing",
                                    "--template", template])
            self.assertEqual((code, out), (0, "INC-0001 is investigating\n"))
            self.assertEqual(run_cli(["render-update", INC + "inc-001-ready.json", "--stage", "ongoing",
                                      "--template", Path(folder) / "missing.md"])[0], 2)

    def test_output_is_ascii_so_any_console_can_print_it(self):
        for command in (["ready", INC + "inc-002-not-ready.json", *POLICY],
                        ["drill", "examples/drills/drill-mistakes.json", *DRILL],
                        ["drill", "examples/drills/drill-mistakes.json", *DRILL, "--format", "html"]):
            _, out, _ = run_cli(command)
            out.encode("ascii")


if __name__ == "__main__":
    unittest.main()
