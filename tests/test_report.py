import re
import unittest

import helpers
from drillkit import drill, render, report

POLICY = helpers.example("policy.json")
CRITERIA = helpers.example("severity.json")


def result_of(name):
    return drill.run(helpers.example(f"drills/{name}.json"), POLICY, CRITERIA)


class FixList(unittest.TestCase):
    def test_fixes_are_derived_from_findings_in_a_fixed_order(self):
        fixes = report.fixes(result_of("drill-mistakes"))
        self.assertEqual([f["finding"] for f in fixes], [
            "deviation:severity-below-criteria", "deviation:severity-changed-without-note",
            "deviation:page-before-readiness", "deviation:paged-wrong-team",
            "metric:page", "metric:acknowledge", "metric:first_update", "metric:cadence",
        ])
        page = next(f for f in fixes if f["finding"] == "metric:page")
        self.assertEqual(page["because"], "The owning team was paged late (31 min against a target of 15 min).")

    def test_clean_drill_has_nothing_to_fix(self):
        result = result_of("drill-clean")
        self.assertEqual(report.fixes(result), [])
        self.assertIn(report.NOTHING_TO_FIX, render.to_markdown(report.document(result)))
        self.assertIn(report.NOTHING_TO_FIX, report.to_html(result))

    def test_step_never_done_is_worded_as_such(self):
        scenario = helpers.example("drills/drill-clean.json")
        scenario["actions"] = [a for a in scenario["actions"] if a["type"] != "acknowledged"]
        fixes = report.fixes(drill.run(scenario, POLICY, CRITERIA))
        self.assertEqual([f["finding"] for f in fixes], ["metric:acknowledge"])
        self.assertIn("never done", fixes[0]["because"])

    def test_every_rule_key_can_be_produced_by_the_drill_runner(self):
        deviations = {"severity-below-criteria", "severity-changed-without-note", "page-before-readiness",
                      "paged-wrong-team"}
        metrics = {m["key"] for m in result_of("drill-clean")["metrics"]} - {"resolve"}
        expected = {f"deviation:{d}" for d in deviations} | {f"metric:{m}" for m in metrics}
        self.assertEqual({key for key, _, _ in report.FIX_RULES}, expected)


class Markdown(unittest.TestCase):
    def test_scorecard_rows(self):
        text = render.to_markdown(report.document(result_of("drill-mistakes")))
        self.assertIn("| Time to page the owning team | 31 min | 15 min | missed |", text)
        self.assertIn("| Time to declare severity | 9 min | 10 min | met |", text)
        self.assertIn("- **Result:** needs work: 1 of 5 targets met, 5 deviations", text)
        self.assertIn("## What to fix before the next drill", text)


class Html(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = report.to_html(result_of("drill-mistakes"))

    def test_page_is_self_contained(self):
        for forbidden in ("http://", "https://", "<script", "<link", "<img", "@import", "url("):
            self.assertNotIn(forbidden, self.html)

    def test_page_supports_light_and_dark(self):
        self.assertIn("prefers-color-scheme:dark", self.html)
        self.assertIn('<meta name="color-scheme" content="light dark">', self.html)

    def test_page_has_the_four_parts(self):
        for heading in ("Scorecard against written targets", "Where the time went",
                        "Deviations from the runbook", "What to fix before the next drill", "Timeline"):
            self.assertIn(f"<h2>{heading}</h2>", self.html)
        self.assertIn("needs work: 1 of 5 targets met, 5 deviations", self.html)
        self.assertEqual(self.html.count('<div class="card">'), 7)
        self.assertEqual(len(re.findall(r'<li><span class="off">', self.html)), 17)

    def test_status_is_written_out_not_only_coloured(self):
        self.assertIn('<span class="badge missed">missed</span>', self.html)
        self.assertIn('<span class="badge met">met</span>', self.html)

    def test_bars_stay_inside_the_chart(self):
        for value in re.findall(r"(?:left|width):([0-9.]+)%", self.html):
            self.assertLessEqual(float(value), 100.0)

    def test_text_from_the_scenario_is_escaped(self):
        scenario = helpers.example("drills/drill-clean.json")
        scenario["title"] = "<b>Sign-in</b> & more"
        scenario["actions"][0]["note"] = "<script>alert(1)</script>"
        html = report.to_html(drill.run(scenario, POLICY, CRITERIA))
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;b&gt;Sign-in&lt;/b&gt; &amp; more", html)

    def test_output_is_deterministic(self):
        self.assertEqual(self.html, report.to_html(result_of("drill-mistakes")))

    def test_demo_page_is_the_committed_example_report(self):
        self.assertEqual(helpers.read("docs/index.html"), helpers.read("examples/output/drill-mistakes.html"))
        self.assertEqual(helpers.read("docs/index.html"), self.html)


if __name__ == "__main__":
    unittest.main()
