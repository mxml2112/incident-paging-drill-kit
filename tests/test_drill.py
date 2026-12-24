import copy
import unittest

import helpers
from drillkit import drill
from drillkit.common import InputError

POLICY = helpers.example("policy.json")
CRITERIA = helpers.example("severity.json")


def clean():
    return helpers.example("drills/drill-clean.json")


def run(scenario, policy=POLICY):
    return drill.run(scenario, policy, CRITERIA)


def metric(result, key):
    return next(m for m in result["metrics"] if m["key"] == key)


def codes(result):
    return [d["code"] for d in result["deviations"]]


def action(scenario, kind, index=0):
    return [a for a in scenario["actions"] if a["type"] == kind][index]


def stamp(minutes):
    """A timestamp 'minutes' after the 10:00 start of the clean scenario."""
    return f"2026-03-10T{10 + minutes // 60:02d}:{minutes % 60:02d}:00+00:00"


class CleanScenario(unittest.TestCase):
    def test_all_targets_met_and_no_deviations(self):
        result = run(clean())
        self.assertEqual(result["summary"], {"targets_met": 5, "targets_total": 5, "deviations": 0, "result": "pass"})
        self.assertEqual(result["severity"], "P1")
        self.assertEqual(result["criteria_proposal"], "P1")

    def test_measured_times(self):
        result = run(clean())
        measured = {m["key"]: (m["minutes"], m["target_minutes"], m["status"]) for m in result["metrics"]}
        self.assertEqual(measured, {
            "declare": (5, 10, "met"),
            "page": (8, 15, "met"),
            "acknowledge": (3, 5, "met"),
            "first_update": (18, 30, "met"),
            "cadence": (27, 30, "met"),
            "status_page": (20, None, "info"),
            "resolve": (52, None, "info"),
        })

    def test_timeline_merges_injects_actions_and_policy_in_order(self):
        timeline = run(clean())["timeline"]
        self.assertEqual([e["minutes"] for e in timeline], sorted(e["minutes"] for e in timeline))
        self.assertEqual({e["kind"] for e in timeline}, {"inject", "action", "policy"})
        page = next(i for i, e in enumerate(timeline) if e.get("type") == "page_sent")
        self.assertEqual(timeline[page + 1]["text"], "Policy pages the primary (Linus V.).")

    def test_result_is_deterministic_and_does_not_change_the_inputs(self):
        scenario, before = clean(), clean()
        self.assertEqual(run(scenario), run(scenario))
        self.assertEqual(scenario, before)


class MistakesScenario(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = run(helpers.example("drills/drill-mistakes.json"))

    def test_scorecard(self):
        measured = {m["key"]: (m["minutes"], m["target_minutes"], m["status"]) for m in self.result["metrics"]}
        self.assertEqual(measured, {
            "declare": (9, 10, "met"),
            "page": (31, 15, "missed"),
            "acknowledge": (8, 5, "missed"),
            "first_update": (47, 30, "missed"),
            "cadence": (41, 30, "missed"),
            "status_page": (None, None, "not recorded"),
            "resolve": (92, None, "info"),
        })
        self.assertEqual(self.result["summary"],
                         {"targets_met": 1, "targets_total": 5, "deviations": 5, "result": "needs work"})

    def test_deviations(self):
        self.assertEqual(codes(self.result), [
            "severity-below-criteria", "page-before-readiness", "paged-wrong-team",
            "severity-changed-without-note", "update-gap",
        ])

    def test_time_to_page_counts_the_page_that_reached_the_owning_team(self):
        self.assertEqual(metric(self.result, "page")["minutes"], 31)  # not the wrong page at +14

    def test_policy_escalation_appears_in_the_timeline(self):
        texts = [e["text"] for e in self.result["timeline"] if e["kind"] == "policy"]
        self.assertEqual(texts, ["Policy pages the primary (Daphne B.).", "Policy pages the secondary (Shaggy R.)."])

    def test_deviations_are_attached_to_the_action_that_caused_them(self):
        wrong_page = next(e for e in self.result["timeline"] if e["text"] == "Paged team 'platform'.")
        self.assertEqual(wrong_page["deviations"], ["page-before-readiness", "paged-wrong-team"])


class EachDeviation(unittest.TestCase):
    def test_page_before_readiness_when_no_check_was_run(self):
        scenario = clean()
        scenario["actions"] = [a for a in scenario["actions"] if a["type"] != "readiness_check"]
        self.assertEqual(codes(run(scenario)), ["page-before-readiness"])

    def test_page_before_readiness_when_the_check_failed(self):
        scenario = clean()
        action(scenario, "readiness_check")["result"] = "fail"
        self.assertEqual(codes(run(scenario)), ["page-before-readiness"])

    def test_page_before_readiness_when_the_check_came_after_the_page(self):
        scenario = clean()
        action(scenario, "readiness_check")["at"] = stamp(9)
        self.assertEqual(codes(run(scenario)), ["page-before-readiness"])

    def test_paged_wrong_team(self):
        scenario = clean()
        scenario["actions"].append({"at": stamp(7), "actor": "Lucy V.", "type": "page_sent", "team": "integrations"})
        result = run(scenario)
        self.assertEqual(codes(result), ["paged-wrong-team"])
        self.assertEqual(metric(result, "page")["minutes"], 8)

    def downgrade(self, note):
        """The criteria give P2; the lead starts at P1 (allowed) and later moves to P2."""
        scenario = clean()
        scenario["injects"][1]["facts"].update(scope="one_customer", workaround=True)
        change = {"at": stamp(30), "actor": "Lucy V.", "type": "declare_severity", "severity": "P2"}
        if note:
            change["note"] = note
        scenario["actions"].append(change)
        return run(scenario)

    def test_severity_changed_without_note(self):
        for note in (None, "   "):
            with self.subTest(note=note):
                result = self.downgrade(note)
                self.assertEqual(codes(result), ["severity-changed-without-note"])
                self.assertIn("from P1 to P2", result["deviations"][0]["message"])

    def test_severity_changed_with_a_note_is_not_a_deviation(self):
        result = self.downgrade("Customer confirmed a workaround: P2-one-customer-workaround.")
        self.assertEqual(codes(result), [])
        self.assertEqual(result["severity"], "P2")

    def test_repeating_the_same_severity_needs_no_note(self):
        scenario = clean()
        scenario["actions"].append({"at": stamp(30), "actor": "Lucy V.", "type": "declare_severity", "severity": "P1"})
        self.assertEqual(codes(run(scenario)), [])

    def test_severity_below_criteria_when_the_facts_decide(self):
        scenario = clean()
        action(scenario, "declare_severity")["severity"] = "P3"
        result = run(scenario)
        self.assertEqual(codes(result), ["severity-below-criteria"])
        self.assertIn("the criteria propose P1", result["deviations"][0]["message"])

    def test_severity_below_criteria_when_a_fact_is_still_unknown(self):
        scenario = clean()
        # Declared at +1, before the +3 inject reveals the scope.
        action(scenario, "declare_severity").update(at=stamp(1), severity="P2", note="First guess.")
        result = run(scenario)
        self.assertEqual(codes(result), ["severity-below-criteria"])
        self.assertIn("handle it as P1", result["deviations"][0]["message"])

    def test_declaring_higher_than_the_criteria_is_allowed(self):
        scenario = clean()
        scenario["injects"][1]["facts"]["scope"] = "some_users"  # criteria now say P3
        result = run(scenario)
        self.assertEqual(result["criteria_proposal"], "P3")
        self.assertEqual(codes(result), [])

    def test_update_gap(self):
        scenario = clean()
        action(scenario, "customer_update", 1)["at"] = stamp(50)  # 18 -> 50 is 32 min
        action(scenario, "resolved")["at"] = stamp(53)
        result = run(scenario)
        self.assertEqual(codes(result), ["update-gap"])
        self.assertIn("between +18 and +50 min (32 min; the cadence is 30 min)", result["deviations"][0]["message"])
        self.assertEqual((metric(result, "cadence")["minutes"], metric(result, "cadence")["status"]), (32, "missed"))

    def test_update_gap_before_resolution_counts(self):
        scenario = clean()
        action(scenario, "customer_update", 1)["at"] = stamp(40)
        action(scenario, "customer_update", 2)["at"] = stamp(76)
        action(scenario, "resolved")["at"] = stamp(75)  # 40 -> 75 with no update
        result = run(scenario)
        self.assertEqual(codes(result), ["update-gap"])
        self.assertEqual(metric(result, "cadence")["minutes"], 35)

    def test_gap_exactly_at_the_cadence_is_kept(self):
        scenario = clean()
        action(scenario, "customer_update", 1)["at"] = stamp(48)  # 18 -> 48 is exactly 30
        self.assertEqual(metric(run(scenario), "cadence")["status"], "met")


class Scoring(unittest.TestCase):
    def test_step_that_never_happened_counts_against_the_target(self):
        scenario = clean()
        scenario["actions"] = [a for a in scenario["actions"] if a["type"] != "acknowledged"]
        result = run(scenario)
        self.assertEqual((metric(result, "acknowledge")["minutes"], metric(result, "acknowledge")["status"]),
                         (None, "not done"))
        self.assertEqual(result["summary"]["targets_met"], 4)
        self.assertEqual(result["summary"]["result"], "needs work")
        self.assertIn("Policy: escalation chain exhausted with no acknowledgement.",
                      [e["text"] for e in result["timeline"]])

    def test_no_customer_update_at_all(self):
        scenario = clean()
        scenario["actions"] = [a for a in scenario["actions"] if a["type"] != "customer_update"]
        result = run(scenario)
        self.assertEqual(metric(result, "first_update")["status"], "not done")
        self.assertEqual(metric(result, "cadence")["status"], "not done")

    def test_targets_come_from_the_policy(self):
        strict = copy.deepcopy(POLICY)
        strict["targets"]["P1"].update(declare_minutes=4, status_page_minutes=15)
        result = run(clean(), strict)
        self.assertEqual(metric(result, "declare")["status"], "missed")
        self.assertEqual((metric(result, "status_page")["target_minutes"], metric(result, "status_page")["status"]),
                         (15, "missed"))
        self.assertEqual(result["summary"]["targets_total"], 6)

    def test_targets_follow_the_final_declared_severity(self):
        scenario = clean()
        action(scenario, "declare_severity").update(severity="P2", note="Drill variation.")
        result = run(scenario)
        self.assertEqual(metric(result, "first_update")["target_minutes"], 60)

    def test_without_a_declaration_the_criteria_set_the_targets(self):
        scenario = clean()
        scenario["actions"] = [a for a in scenario["actions"] if a["type"] != "declare_severity"]
        result = run(scenario)
        self.assertEqual(result["severity"], "P1")
        self.assertEqual(metric(result, "declare")["status"], "not done")

    def test_seconds_are_kept_to_a_tenth_of_a_minute(self):
        scenario = clean()
        action(scenario, "declare_severity")["at"] = "2026-03-10T10:05:30+00:00"
        self.assertEqual(metric(run(scenario), "declare")["minutes"], 5.5)

    def test_actions_recorded_in_another_offset_are_placed_correctly(self):
        scenario = clean()
        action(scenario, "acknowledged")["at"] = "2026-03-10T05:11:00-05:00"
        self.assertEqual(metric(run(scenario), "acknowledge")["minutes"], 3)


class UnusableScenarios(unittest.TestCase):
    def assert_rejected(self, damage, policy=POLICY):
        scenario = clean()
        damage(scenario)
        with self.assertRaises(InputError):
            run(scenario, policy)

    def test_missing_team(self):
        self.assert_rejected(lambda s: s.pop("team"))

    def test_team_not_in_the_policy(self):
        self.assert_rejected(lambda s: s.update(team="backend"))

    def test_timestamp_without_offset(self):
        self.assert_rejected(lambda s: s["actions"][0].update(at="2026-03-10T10:05:00"))

    def test_unknown_action_type(self):
        self.assert_rejected(lambda s: s["actions"][0].update(type="panic"))

    def test_event_before_the_start(self):
        self.assert_rejected(lambda s: s["actions"][0].update(at="2026-03-10T09:59:00+00:00"))

    def test_no_injects(self):
        self.assert_rejected(lambda s: s.update(injects=[]))

    def test_declaration_without_a_valid_severity(self):
        self.assert_rejected(lambda s: s["actions"][0].update(severity="SEV1"))

    def test_wrong_fact_value_is_rejected_even_when_a_later_inject_overwrites_it(self):
        def damage(scenario):
            scenario["injects"][0]["facts"] = {"impact": "catastrophic"}
            scenario["injects"].append({"at": scenario["injects"][-1]["at"], "text": "Correction.",
                                        "facts": {"impact": "unavailable"}})
        self.assert_rejected(damage)

    def test_fields_of_the_wrong_type(self):
        cases = {
            "facts as a list": lambda s: s["injects"][0].update(facts=[1]),
            "roles as a list": lambda s: s.update(roles=["Velma D."]),
            "title as a number": lambda s: s.update(title=5),
            "note as a number": lambda s: s["actions"][0].update(note=5),
            "actor as a number": lambda s: s["actions"][0].update(actor=5),
        }
        for name, damage in cases.items():
            with self.subTest(name=name):
                self.assert_rejected(damage)

    def test_fact_outside_the_criteria(self):
        self.assert_rejected(lambda s: s["injects"][0]["facts"].update(impact="catastrophic"))


if __name__ == "__main__":
    unittest.main()
