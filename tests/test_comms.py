import unittest

import helpers
from drillkit import comms
from drillkit.common import InputError


def open_record(**changes):
    record = helpers.example("incidents/inc-001-ready.json")
    record.update(changes)
    return record


def resolved_record(**changes):
    record = helpers.example("incidents/inc-001-resolved.json")
    record.update(changes)
    return record


def refusal(record, stage, audience="customer", template=None):
    with unittest.TestCase().assertRaises(comms.RenderRefused) as caught:
        comms.render(record, stage, audience, template)
    return caught.exception.reasons


class Rendering(unittest.TestCase):
    def test_every_built_in_template_renders_completely(self):
        for audience in comms.AUDIENCES:
            for stage in comms.STAGES:
                with self.subTest(audience=audience, stage=stage):
                    record = resolved_record() if stage == "resolved" else open_record()
                    text = comms.render(record, stage, audience)
                    self.assertNotIn("{{", text)
                    self.assertIn("INC-0001", text)
                    self.assertTrue(text.endswith("\n"))

    def test_initial_customer_update_states_facts_and_next_update_but_no_cause(self):
        text = comms.render(open_record(), "initial")
        self.assertIn("Hello MXML Snoopy Company team,", text)
        self.assertIn("Started: 2026-03-10 02:10 UTC+00:00", text)
        self.assertIn("2026-03-10 03:10 UTC+00:00", text)
        self.assertNotIn("credentials", text)  # the hypothesis stays in the record

    def test_customer_updates_never_carry_the_contact_address(self):
        for stage in ("initial", "ongoing"):
            self.assertNotIn("example.com", comms.render(open_record(), stage))

    def test_resolved_update_carries_cause_and_prevention(self):
        text = comms.render(resolved_record(), "resolved")
        self.assertIn("Cause: The storage credentials were rotated", text)
        self.assertIn("Resolved: 2026-03-10 03:45 UTC+00:00", text)

    def test_custom_template(self):
        text = comms.render(open_record(), "ongoing", template="{{ id }} / {{severity}} / {{customer}}")
        self.assertEqual(text, "INC-0001 / P1 / MXML Snoopy Company\n")


class Refusals(unittest.TestCase):
    def test_refuses_when_the_record_has_no_value_for_a_placeholder(self):
        reasons = refusal(open_record(current_status="", next_update_at=None), "initial")
        self.assertEqual(reasons, ["the record has no value for: current_status, next_update_at_text"])

    def test_refuses_an_unknown_placeholder_in_a_custom_template(self):
        reasons = refusal(open_record(), "ongoing", template="{{id}}: {{eta}} {{mood}}")
        self.assertEqual(reasons, ["the record has no value for: eta, mood"])

    def test_refuses_a_timestamp_that_does_not_state_its_offset(self):
        reasons = refusal(open_record(started_at="2026-03-10 02:10"), "initial")
        self.assertEqual(reasons, ["the record has no value for: started_at_text"])

    def test_refuses_root_cause_in_the_record_before_resolution(self):
        for field in comms.SPECULATION_FIELDS:
            for stage in ("initial", "ongoing"):
                with self.subTest(field=field, stage=stage):
                    reasons = refusal(open_record(**{field: "Probably the credential rotation."}), stage)
                    self.assertEqual(len(reasons), 1)
                    self.assertIn(f"'{field}' while the incident is not resolved", reasons[0])

    def test_refuses_a_template_that_uses_root_cause_before_resolution(self):
        reasons = refusal(open_record(), "ongoing", template="{{id}} cause: {{root_cause}}")
        self.assertIn("the template uses 'root_cause', which may only appear in a 'resolved' update", reasons)

    def test_refuses_the_resolved_update_for_an_open_incident(self):
        reasons = refusal(open_record(), "resolved")
        self.assertIn("the 'resolved' update was requested but the record status is 'investigating'", reasons)

    def test_refuses_the_resolved_update_without_a_resolution_time(self):
        reasons = refusal(resolved_record(resolved_at=""), "resolved")
        self.assertEqual(reasons, ["the record has no value for: resolved_at_text"])

    def test_refuses_a_template_that_uses_the_hypothesis(self):
        for stage, record in (("ongoing", open_record()), ("resolved", resolved_record(hypothesis="x"))):
            with self.subTest(stage=stage):
                reasons = refusal(record, stage, template="{{id}}: we think {{hypothesis}}")
                self.assertEqual(reasons, ["the template uses 'hypothesis', which is never sent to anyone"])

    def test_every_reason_is_reported_at_once(self):
        record = open_record(root_cause="A guess.", current_status="")
        reasons = refusal(record, "initial", template="{{current_status}} {{root_cause}} {{hypothesis}}")
        self.assertEqual(len(reasons), 4)

    def test_interim_update_is_allowed_after_resolution_with_a_known_cause(self):
        # A late 'ongoing' message for a resolved record is not speculation.
        text = comms.render(resolved_record(current_status="Monitoring.", next_update_at="2026-03-10T04:15:00+00:00"),
                            "ongoing")
        self.assertIn("Monitoring.", text)

    def test_unknown_stage_or_audience_is_an_input_error(self):
        with self.assertRaises(InputError):
            comms.render(open_record(), "postmortem")
        with self.assertRaises(InputError):
            comms.render(open_record(), "initial", "press")
        with self.assertRaises(InputError):
            comms.render(open_record(), "postmortem", template="{{id}}")


if __name__ == "__main__":
    unittest.main()
