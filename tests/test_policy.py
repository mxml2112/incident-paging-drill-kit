import unittest
from datetime import datetime

import helpers
from helpers import ALL_DAYS, WEEKDAYS, always, mini_policy, rotation
from drillkit import policy
from drillkit.common import InputError

POLICY = helpers.example("policy.json")
FLAWED = helpers.example("policy-flawed.json")


def at(text):
    return datetime.fromisoformat(text)


def simulate(severity, team, when, rules=POLICY, **kwargs):
    return policy.simulate(rules, severity, team, at(when), **kwargs)


def who(result):
    return [(e["offset_minutes"], e["channel"], e["step"], e["person"]) for e in result["timeline"]]


class Simulation(unittest.TestCase):
    def test_p1_on_a_weekday_pages_the_day_shift_and_escalates(self):
        result = simulate("P1", "platform", "2026-03-10T10:00:00+00:00")  # Tuesday
        self.assertTrue(result["business_hours"])
        self.assertEqual(result["action"], "page")
        self.assertEqual(who(result), [
            (0, "page", "primary", "Linus V."),
            (5, "page", "secondary", "Hobbes W."),
            (15, "page", "manager", "Velma D."),
        ])
        self.assertEqual(result["exhausted_at"], "2026-03-10T10:30:00+00:00")

    def test_p1_at_night_pages_immediately_and_reaches_the_night_shift(self):
        result = simulate("P1", "platform", "2026-03-10T02:30:00+00:00")
        self.assertFalse(result["business_hours"])
        self.assertEqual(result["action"], "page")
        self.assertEqual(who(result)[0], (0, "page", "primary", "Hobbes W."))
        self.assertEqual(who(result)[1], (5, "page", "secondary", "Linus V."))

    def test_p1_at_the_weekend_pages_immediately(self):
        result = simulate("P1", "platform", "2026-03-14T12:00:00+00:00")  # Saturday
        self.assertFalse(result["business_hours"])
        self.assertEqual(who(result)[0], (0, "page", "primary", "Linus V."))

    def test_p2_in_business_hours_pages(self):
        result = simulate("P2", "platform", "2026-03-10T10:00:00+00:00")
        self.assertEqual(result["action"], "page")
        self.assertEqual(len(result["timeline"]), 3)
        self.assertIsNone(result["deferred_page_at"])

    def test_p2_at_night_notifies_and_pages_when_business_hours_open(self):
        result = simulate("P2", "platform", "2026-03-10T02:30:00+00:00")
        self.assertEqual(result["action"], "notify")
        self.assertEqual(who(result)[0], (0, "notify", "team chat", "Hobbes W."))
        self.assertEqual(result["deferred_page_at"], "2026-03-10T08:00:00+00:00")
        self.assertEqual(who(result)[1], (330, "page", "primary", "Linus V."))

    def test_p2_at_the_weekend_waits_for_monday(self):
        result = simulate("P2", "integrations", "2026-03-14T21:40:00+00:00")
        self.assertEqual(result["action"], "notify")
        self.assertEqual(result["deferred_page_at"], "2026-03-16T08:00:00+00:00")
        self.assertEqual(who(result)[1][3], "Shaggy R.")  # Monday 03:00 at UTC-05:00

    def test_p3_and_p4_never_page(self):
        for severity in ("P3", "P4"):
            for when in ("2026-03-10T10:00:00+00:00", "2026-03-14T02:00:00+00:00"):
                with self.subTest(severity=severity, when=when):
                    result = simulate(severity, "platform", when)
                    self.assertEqual((result["action"], result["timeline"]), ("none", []))

    def test_acknowledgement_stops_the_escalation(self):
        early = simulate("P1", "platform", "2026-03-10T10:00:00+00:00", ack_after=3)
        self.assertEqual((early["acknowledged_by"], len(early["timeline"])), ("Linus V.", 1))
        late = simulate("P1", "platform", "2026-03-10T10:00:00+00:00", ack_after=7)
        self.assertEqual((late["acknowledged_by"], len(late["timeline"])), ("Hobbes W.", 2))
        self.assertIsNone(late["exhausted_at"])

    def test_acknowledgement_exactly_at_the_timeout_belongs_to_the_next_step(self):
        result = simulate("P1", "platform", "2026-03-10T10:00:00+00:00", ack_after=5)
        self.assertEqual(result["acknowledged_by"], "Hobbes W.")

    def test_each_step_resolves_the_person_when_it_fires(self):
        # Paged at 19:58: primary is the day shift. The secondary step fires at 20:03,
        # after the 20:00 handover, so it reaches the night secondary.
        result = simulate("P1", "platform", "2026-03-10T19:58:00+00:00")
        self.assertEqual(who(result)[:2], [(0, "page", "primary", "Linus V."), (5, "page", "secondary", "Linus V.")])

    def test_schedule_gap_skips_the_step_without_waiting(self):
        result = simulate("P1", "platform", "2026-03-14T22:00:00+00:00", rules=FLAWED)
        self.assertEqual(who(result)[:2], [(0, "page", "primary", None), (0, "page", "secondary", "Hobbes W.")])
        self.assertIn("schedule gap", result["timeline"][0]["then"])

    def test_unusable_requests_are_input_errors(self):
        with self.assertRaises(InputError):
            simulate("P1", "backend", "2026-03-10T10:00:00+00:00")
        with self.assertRaises(InputError):
            simulate("P0", "platform", "2026-03-10T10:00:00+00:00")
        with self.assertRaises(InputError):
            simulate("P1", "platform", "2026-03-10T10:00:00")

    def test_text_rendering_names_people_and_times(self):
        from drillkit import render
        text = render.to_text(policy.simulation_document(simulate("P1", "platform", "2026-03-10T02:30:00+00:00")))
        self.assertIn("+5 min   Tue 02:35  page     secondary  Linus V.", text)
        self.assertIn("Nobody was paged.", text)


class TimezoneBoundary(unittest.TestCase):
    def test_rotation_days_follow_the_rotation_offset_not_utc(self):
        # Friday 04:30 UTC is still Thursday 23:30 at UTC-05:00: the Mon-Thu person.
        thursday_local = simulate("P1", "integrations", "2026-03-13T04:30:00+00:00")
        self.assertEqual(who(thursday_local)[0][3], "Shaggy R.")
        # One hour later it is Friday 00:30 local: the Fri-Sun person.
        friday_local = simulate("P1", "integrations", "2026-03-13T05:30:00+00:00")
        self.assertEqual(who(friday_local)[0][3], "Daphne B.")

    def test_chain_crosses_local_midnight(self):
        # 23:58 Thursday local: primary is Thursday's, the secondary step fires on Friday local.
        result = simulate("P1", "integrations", "2026-03-13T04:58:00+00:00")
        self.assertEqual([entry[3] for entry in who(result)[:2]], ["Shaggy R.", "Shaggy R."])

    def test_same_instant_in_another_offset_gives_the_same_answer(self):
        utc = simulate("P1", "integrations", "2026-03-13T04:30:00+00:00")
        local = simulate("P1", "integrations", "2026-03-12T23:30:00-05:00")
        tokyo = simulate("P1", "integrations", "2026-03-13T13:30:00+09:00")
        self.assertEqual(who(utc), who(local))
        self.assertEqual(who(utc), who(tokyo))

    def test_business_hours_use_their_own_offset(self):
        # 03:30 at UTC-05:00 is 08:30 UTC on a Tuesday: inside business hours.
        self.assertTrue(policy.is_business_hours(POLICY, at("2026-03-10T03:30:00-05:00")))
        # Monday 20:30 at UTC-05:00 is Tuesday 01:30 UTC: outside.
        self.assertFalse(policy.is_business_hours(POLICY, at("2026-03-09T20:30:00-05:00")))
        # Friday 19:00 at UTC-05:00 is already Saturday in UTC.
        self.assertFalse(policy.is_business_hours(POLICY, at("2026-03-13T19:00:00-05:00")))
        # Monday 09:00 at UTC+09:00 is Monday 00:00 UTC: local morning, but not business hours.
        self.assertFalse(policy.is_business_hours(POLICY, at("2026-03-09T09:00:00+09:00")))

    def test_business_hours_boundaries(self):
        self.assertTrue(policy.is_business_hours(POLICY, at("2026-03-10T08:00:00+00:00")))
        self.assertTrue(policy.is_business_hours(POLICY, at("2026-03-10T17:59:00+00:00")))
        self.assertFalse(policy.is_business_hours(POLICY, at("2026-03-10T18:00:00+00:00")))

    def test_p2_decision_is_made_in_business_hours_offset(self):
        self.assertEqual(simulate("P2", "integrations", "2026-03-10T03:30:00-05:00")["action"], "page")
        self.assertEqual(simulate("P2", "integrations", "2026-03-09T20:30:00-05:00")["action"], "notify")


def lint_codes(rules):
    return [f.code for f in policy.lint(rules)]


class Lint(unittest.TestCase):
    def test_example_policy_is_clean(self):
        self.assertEqual(policy.lint(POLICY), [])
        self.assertEqual(policy.lint(mini_policy()), [])

    def test_flawed_example_has_the_two_planted_flaws(self):
        findings = policy.lint(FLAWED)
        self.assertEqual([f.code for f in findings], ["schedule-gap", "double-duty"])
        self.assertIn("Sat 20:00 to Sun 08:00; Sun 20:00 to Mon 08:00", findings[0].message)
        self.assertIn("Hobbes W.", findings[1].message)
        self.assertIn("Fri 05:00 to Mon 05:00 (UTC)", findings[1].message)

    def test_schedule_gap(self):
        rules = mini_policy()
        rules["teams"]["core"]["rotations"]["primary"] = rotation((WEEKDAYS, "00:00", "24:00", "Linus V."))
        findings = policy.lint(rules)
        self.assertEqual([f.code for f in findings], ["schedule-gap"])
        self.assertIn("Sat 00:00 to Mon 00:00", findings[0].message)
        self.assertEqual(findings[0].field, "teams.core.rotations.primary")

    def test_schedule_gap_of_a_whole_rotation(self):
        rules = mini_policy()
        rules["teams"]["core"]["rotations"]["primary"] = rotation()
        self.assertIn("the whole week", policy.lint(rules)[0].message)

    def test_overnight_shift_wraps_without_a_gap(self):
        rules = mini_policy()
        rules["teams"]["core"]["rotations"]["primary"] = rotation(
            (ALL_DAYS, "08:00", "20:00", "Linus V."), (ALL_DAYS, "20:00", "08:00", "Daphne B."))
        self.assertEqual(policy.lint(rules), [])

    def test_shift_overlap(self):
        rules = mini_policy()
        rules["teams"]["core"]["rotations"]["primary"] = rotation(
            (ALL_DAYS, "00:00", "13:00", "Linus V."), (ALL_DAYS, "12:00", "24:00", "Daphne B."))
        findings = policy.lint(rules)
        self.assertEqual([f.code for f in findings], ["shift-overlap"])
        self.assertIn("Mon 12:00 to Mon 13:00", findings[0].message)

    def test_double_duty_across_teams_and_offsets(self):
        rules = mini_policy()
        # Linus V. is on call for 'core' all week (UTC). In 'edge' he covers Monday at UTC-05:00.
        rules["teams"]["edge"] = {
            "rotations": {
                "primary": rotation((["mon"], "00:00", "24:00", "Linus V."),
                                    (ALL_DAYS[1:], "00:00", "24:00", "Shaggy R."), offset="-05:00"),
                "secondary": always("Daphne B.", offset="-05:00"),
            },
            "escalation": [
                {"step": "primary", "rotation": "primary", "ack_timeout_minutes": 5},
                {"step": "secondary", "rotation": "secondary", "ack_timeout_minutes": 5},
            ],
        }
        findings = policy.lint(rules)
        self.assertEqual([f.code for f in findings], ["double-duty"])
        self.assertIn("Linus V. is on call for 'core' and 'edge'", findings[0].message)
        self.assertIn("Mon 05:00 to Tue 05:00 (UTC)", findings[0].message)

    def test_same_person_in_two_rotations_of_one_team_is_not_double_duty(self):
        rules = mini_policy()
        rules["teams"]["core"]["escalation"].append({"step": "backup", "rotation": "primary", "ack_timeout_minutes": 5})
        self.assertNotIn("double-duty", lint_codes(rules))

    def test_single_person_chain_with_one_step(self):
        rules = mini_policy()
        rules["teams"]["core"]["escalation"] = rules["teams"]["core"]["escalation"][:1]
        findings = policy.lint(rules)
        self.assertEqual([f.code for f in findings], ["single-person-chain"])
        self.assertIn("only Linus V. during the whole week", findings[0].message)

    def test_single_person_chain_during_a_window(self):
        rules = mini_policy()
        team = rules["teams"]["core"]
        team["rotations"]["secondary"] = rotation(
            (WEEKDAYS, "00:00", "24:00", "Hobbes W."), (["sat", "sun"], "00:00", "24:00", "Linus V."))
        team["escalation"] = team["escalation"][:2]  # no manager behind them
        findings = policy.lint(rules)
        self.assertEqual([f.code for f in findings], ["single-person-chain"])
        self.assertIn("only Linus V. during Sat 00:00 to Mon 00:00 (UTC)", findings[0].message)

    def test_missing_timezone_on_a_rotation_and_on_business_hours(self):
        rules = mini_policy()
        del rules["teams"]["core"]["rotations"]["secondary"]["utc_offset"]
        del rules["business_hours"]["utc_offset"]
        findings = policy.lint(rules)
        self.assertEqual([f.code for f in findings], ["missing-timezone", "missing-timezone"])
        self.assertEqual({f.field for f in findings}, {"business_hours", "teams.core.rotations.secondary"})

    def test_p1_path_that_depends_on_business_hours(self):
        for rule in ({"action": "page", "when": "business_hours", "otherwise": "notify"},
                     {"action": "notify"}, {"action": "none"}):
            with self.subTest(rule=rule):
                rules = mini_policy()
                rules["severity_rules"]["P1"] = rule
                self.assertEqual(lint_codes(rules), ["p1-depends-on-business-hours"])

    def test_unknown_rotation(self):
        rules = mini_policy()
        rules["teams"]["core"]["escalation"][1]["rotation"] = "tertiary"
        findings = policy.lint(rules)
        self.assertEqual([f.code for f in findings], ["unknown-rotation"])
        self.assertIn("'tertiary'", findings[0].message)

    def test_every_finding_has_a_fix_hint(self):
        for finding in policy.lint(FLAWED):
            self.assertTrue(finding.hint)
            self.assertEqual(finding.level, "error")

    def test_policy_that_cannot_be_read_is_an_input_error(self):
        cases = {
            "no teams": lambda p: p.update(teams={}),
            "bad clock": lambda p: p["business_hours"].update(start="8am"),
            "bad offset": lambda p: p["business_hours"].update(utc_offset="UTC"),
            "bad day": lambda p: p["teams"]["core"]["rotations"]["primary"]["shifts"][0].update(days=["monday"]),
            "no timeout": lambda p: p["teams"]["core"]["escalation"][0].pop("ack_timeout_minutes"),
            "no rules": lambda p: p.pop("severity_rules"),
            "offset that does not exist": lambda p: p["teams"]["core"]["rotations"]["primary"].update(utc_offset="+99:99"),
            "business hours across midnight": lambda p: p["business_hours"].update(start="22:00", end="06:00"),
            "business hours of zero length": lambda p: p["business_hours"].update(start="08:00", end="08:00"),
            "unknown fallback": lambda p: p["severity_rules"]["P2"].update(otherwise="banana"),
            "targets not an object": lambda p: p.update(targets=[]),
            "target as text": lambda p: p["targets"]["P1"].update(page_minutes="15"),
            "target of zero": lambda p: p["targets"]["P1"].update(page_minutes=0),
            "misspelt target": lambda p: p["targets"]["P1"].update(page_minute=15),
            "targets for a level that does not exist": lambda p: p["targets"].update(P5={}),
            "timeout as a boolean": lambda p: p["teams"]["core"]["escalation"][0].update(ack_timeout_minutes=True),
        }
        for name, damage in cases.items():
            with self.subTest(name=name):
                rules = mini_policy()
                damage(rules)
                with self.assertRaises(InputError):
                    policy.lint(rules)
                with self.assertRaises(InputError):
                    policy.simulate(rules, "P2", "core", at("2026-03-14T21:40:00+00:00"))

    def test_a_policy_without_targets_is_still_valid(self):
        rules = mini_policy()
        rules.pop("targets")
        self.assertEqual(policy.lint(rules), [])


if __name__ == "__main__":
    unittest.main()
