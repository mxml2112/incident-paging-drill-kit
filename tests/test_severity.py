import copy
import unittest

import helpers
from drillkit import severity
from drillkit.common import InputError

CRITERIA = helpers.example("severity.json")
BASE = {
    "environment": "production", "scope": "one_customer", "impact": "degraded",
    "workaround": True, "data_risk": "none", "safety_or_regulatory": False,
}


def classify(**facts):
    return severity.classify(CRITERIA, {**BASE, **facts})


class EachLevel(unittest.TestCase):
    def assert_level(self, level, rule, **facts):
        result = classify(**facts)
        self.assertTrue(result["decided"])
        self.assertEqual(result["proposed"], level)
        self.assertEqual(result["candidates"], [level])
        self.assertIn(rule, [m["id"] for m in result["matched"]])
        self.assertEqual(result["unknown_facts"], [])

    def test_p1_safety_or_regulatory(self):
        self.assert_level("P1", "P1-safety-regulatory", safety_or_regulatory=True)

    def test_p1_data_loss_and_exposure(self):
        self.assert_level("P1", "P1-data", data_risk="loss")
        self.assert_level("P1", "P1-data", data_risk="exposure")

    def test_p1_unavailable_for_all_customers(self):
        self.assert_level("P1", "P1-outage-all", scope="all_customers", impact="unavailable")

    def test_p1_one_customer_blocked_without_workaround(self):
        self.assert_level("P1", "P1-one-customer-blocked", impact="unavailable", workaround=False)

    def test_p2_degraded_for_all_customers(self):
        self.assert_level("P2", "P2-degraded-all", scope="all_customers")

    def test_p2_one_customer_unavailable_with_workaround(self):
        self.assert_level("P2", "P2-one-customer-workaround", impact="unavailable")

    def test_p2_one_customer_degraded_without_workaround(self):
        self.assert_level("P2", "P2-one-customer-degraded", workaround=False)

    def test_p3_some_users(self):
        self.assert_level("P3", "P3-some-users", scope="some_users", impact="unavailable")

    def test_p3_one_customer_degraded_with_workaround(self):
        self.assert_level("P3", "P3-one-customer-degraded-workaround")

    def test_p3_non_production_blocked(self):
        self.assert_level("P3", "P3-non-production-blocked", environment="staging", impact="unavailable")

    def test_p4_is_the_default_when_nothing_matches(self):
        result = classify(impact="minor")
        self.assertEqual(result["proposed"], "P4")
        self.assertEqual(result["matched"], [])
        self.assertIn("no criterion of a higher level", result["message"])

    def test_non_production_never_reaches_p1(self):
        result = classify(environment="sandbox", safety_or_regulatory=True, data_risk="loss", impact="unavailable")
        self.assertEqual(result["proposed"], "P3")


class UnknownFacts(unittest.TestCase):
    def test_cannot_decide_between_p1_and_p2_until_workaround_is_known(self):
        result = classify(impact="unavailable", workaround=None)
        self.assertFalse(result["decided"])
        self.assertIsNone(result["proposed"])
        self.assertEqual(result["candidates"], ["P1", "P2"])
        self.assertEqual(result["handle_as"], "P1")
        self.assertEqual([u["fact"] for u in result["unknown_facts"]], ["workaround"])
        self.assertEqual(result["message"], "Cannot decide between P1 and P2 until 'workaround' is known.")
        self.assertEqual({p["id"] for p in result["pending"]},
                         {"P1-one-customer-blocked", "P2-one-customer-workaround"})

    def test_unknown_fact_that_cannot_change_the_outcome_is_not_asked_for(self):
        result = classify(scope="all_customers", impact="unavailable", workaround=None)
        self.assertTrue(result["decided"])
        self.assertEqual(result["proposed"], "P1")
        self.assertEqual(result["unknown_facts"], [])

    def test_one_decisive_fact_is_enough(self):
        result = severity.classify(CRITERIA, {"environment": "production", "safety_or_regulatory": True})
        self.assertEqual(result["proposed"], "P1")

    def test_nothing_known_lists_every_level_as_candidate(self):
        result = severity.classify(CRITERIA, {})
        self.assertEqual(result["candidates"], ["P1", "P2", "P3", "P4"])
        self.assertEqual(len(result["unknown_facts"]), len(CRITERIA["facts"]))

    def test_the_word_unknown_and_null_mean_the_same(self):
        self.assertEqual(classify(impact="unavailable", workaround="unknown"),
                         classify(impact="unavailable", workaround=None))

    def test_several_unknowns_are_joined_in_the_message(self):
        result = classify(scope="all_customers", impact=None, workaround=None)
        self.assertIn("until 'impact' is known", result["message"])
        self.assertEqual(result["candidates"], ["P1", "P2", "P4"])


class Inputs(unittest.TestCase):
    def test_value_outside_the_closed_set_is_rejected(self):
        with self.assertRaises(InputError):
            classify(impact="catastrophic")

    def test_boolean_fact_does_not_accept_a_number(self):
        with self.assertRaises(InputError):
            classify(workaround=1)

    def test_fact_not_in_the_criteria_is_rejected(self):
        with self.assertRaises(InputError):
            classify(mood="angry")

    def test_classify_is_pure(self):
        criteria, facts = copy.deepcopy(CRITERIA), dict(BASE)
        first = severity.classify(criteria, facts)
        self.assertEqual(criteria, CRITERIA)
        self.assertEqual(facts, BASE)
        self.assertEqual(first, severity.classify(criteria, facts))

    def test_criteria_with_a_rule_on_an_undefined_fact_are_rejected(self):
        broken = copy.deepcopy(CRITERIA)
        broken["levels"][0]["rules"][0]["when"]["weather"] = "bad"
        with self.assertRaises(InputError):
            severity.classify(broken, BASE)

    def test_criteria_of_the_wrong_shape_are_rejected(self):
        cases = {
            "level is text": lambda c: c["levels"].__setitem__(0, "P1"),
            "rules is an object": lambda c: c["levels"][0].update(rules={"a": 1}),
            "rule is text": lambda c: c["levels"][0]["rules"].__setitem__(0, "x"),
        }
        for name, damage in cases.items():
            with self.subTest(name=name):
                broken = copy.deepcopy(CRITERIA)
                damage(broken)
                with self.assertRaises(InputError):
                    severity.classify(broken, BASE)

    def test_facts_no_rule_reads_do_not_slow_the_search_down(self):
        # 60 unknown yes/no facts would be 2**60 completions if they were all tried.
        wide = copy.deepcopy(CRITERIA)
        wide["facts"].update({f"extra_{n}": {"question": "?", "values": [True, False]} for n in range(60)})
        result = severity.classify(wide, {})
        plain = severity.classify(CRITERIA, {})
        self.assertEqual(result["candidates"], plain["candidates"])
        self.assertEqual(result["unknown_facts"], plain["unknown_facts"])

    def test_criteria_with_levels_out_of_order_are_rejected(self):
        broken = copy.deepcopy(CRITERIA)
        broken["levels"].reverse()
        with self.assertRaises(InputError):
            severity.validate_criteria(broken)


class CriteriaDocument(unittest.TestCase):
    def test_runbook_document_is_generated_from_the_config(self):
        generated = severity.criteria_markdown(CRITERIA, source="examples/severity.json")
        self.assertEqual(helpers.read("runbook/SEVERITY_CRITERIA.md"), generated,
                         "runbook/SEVERITY_CRITERIA.md drifted; run: python -m drillkit criteria-doc "
                         "examples/severity.json --output runbook/SEVERITY_CRITERIA.md")

    def test_document_names_every_rule_and_fact(self):
        text = severity.criteria_markdown(CRITERIA)
        for level in CRITERIA["levels"]:
            for rule in level["rules"]:
                self.assertIn(rule["id"], text)
        for fact in CRITERIA["facts"]:
            self.assertIn(f"| {fact} |", text)


if __name__ == "__main__":
    unittest.main()
