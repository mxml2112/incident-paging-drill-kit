import unittest

import helpers
from drillkit import readiness

POLICY = helpers.example("policy.json")


def check(policy=POLICY, **changes):
    record = helpers.example("incidents/inc-001-ready.json")
    record.update(changes)
    return readiness.check(record, policy)


def codes(result):
    return [f.code for f in result["findings"]]


class Ready(unittest.TestCase):
    def test_example_record_is_ready_and_gets_a_pager_text(self):
        result = check()
        self.assertTrue(result["ready"])
        self.assertEqual(result["findings"], [])
        self.assertTrue(result["pager_text"].startswith("[P1] INC-0001 "))
        self.assertIn("Team: platform", result["pager_text"])

    def test_pager_text_never_carries_the_customer_contact(self):
        self.assertNotIn("example.com", check()["pager_text"])

    def test_not_ready_record_has_no_pager_text(self):
        result = check(tried="")
        self.assertFalse(result["ready"])
        self.assertIsNone(result["pager_text"])


class Findings(unittest.TestCase):
    def test_severity_of_the_wrong_type_is_a_finding_not_a_crash(self):
        result = check(declared_severity=["P1"])
        self.assertFalse(result["ready"])
        self.assertIn("severity-missing", codes(result))
        self.assertIsNone(result["severity"])

    def test_missing_field_for_each_required_p1_field(self):
        for field in readiness.REQUIRED_FIELDS["P1"]:
            with self.subTest(field=field):
                result = check(**{field: "  "})
                finding = next(f for f in result["findings"] if f.code == "missing-field")
                self.assertEqual((finding.field, finding.level), (field, "error"))
                self.assertTrue(finding.hint)
                self.assertFalse(result["ready"])

    def test_required_fields_depend_on_severity(self):
        p3 = check(declared_severity="P3", customer_contact="", tried="", evidence="", steps_to_reproduce="")
        self.assertNotIn("missing-field", codes(p3))
        self.assertNotIn("missing-evidence", codes(p3))
        p4 = check(declared_severity="P4", impact="", scope="", started_at="", detected_at="")
        self.assertNotIn("missing-field", codes(p4))

    def test_missing_evidence_needs_steps_or_evidence(self):
        self.assertIn("missing-evidence", codes(check(evidence="", steps_to_reproduce="")))
        self.assertNotIn("missing-evidence", codes(check(evidence="", steps_to_reproduce="Open Exports, run the job.")))
        self.assertNotIn("missing-evidence", codes(check(evidence="Run 02:10 failed.", steps_to_reproduce="")))

    def test_vague_language_is_a_warning_that_does_not_block(self):
        for text in ("Export fails at upload, fix ASAP", "urgent!!! export fails at upload",
                     "Export fails at upload. Needed immediately", "URGENT export fails at upload"):
            with self.subTest(text=text):
                result = check(summary=text)
                finding = next(f for f in result["findings"] if f.code == "vague-language")
                self.assertEqual((finding.level, finding.field), ("warning", "summary"))
                self.assertTrue(result["ready"])

    def test_plain_text_is_not_vague(self):
        self.assertNotIn("vague-language", codes(check(impact="An urgent care clinic cannot export records.")))

    def test_not_working_without_an_observable_symptom(self):
        result = check(summary="The portal is not working for the customer")
        self.assertIn("no-observable-symptom", codes(result))
        self.assertFalse(result["ready"])

    def test_not_working_with_an_observable_symptom_is_accepted(self):
        for text in ("Export not working: the upload step returns HTTP 503",
                     "Sign-in is broken, users see \"session expired\" after the password step"):
            with self.subTest(text=text):
                self.assertNotIn("no-observable-symptom", codes(check(summary=text)))

    def test_timestamp_without_timezone(self):
        result = check(started_at="2026-03-10T02:10:00")
        finding = next(f for f in result["findings"] if f.code == "timestamp-without-timezone")
        self.assertEqual(finding.field, "started_at")
        self.assertFalse(result["ready"])

    def test_timestamp_invalid(self):
        result = check(detected_at="yesterday around two")
        self.assertEqual([f.field for f in result["findings"] if f.code == "timestamp-invalid"], ["detected_at"])

    def test_timestamp_with_z_suffix_or_offset_is_accepted(self):
        self.assertEqual(codes(check(started_at="2026-03-10T02:10:00Z")), [])
        self.assertEqual(codes(check(started_at="2026-03-09T21:10:00-05:00")), [])

    def test_start_after_detection_is_a_warning(self):
        result = check(started_at="2026-03-10T02:40:00+00:00")
        self.assertEqual(codes(result), ["start-after-detection"])
        self.assertTrue(result["ready"])

    def test_start_and_detection_are_compared_across_offsets(self):
        # 21:20 at -05:00 is 02:20 UTC, before the 02:25 UTC detection.
        self.assertEqual(codes(check(started_at="2026-03-09T21:20:00-05:00")), [])

    def test_unknown_team(self):
        result = check(owning_team="backend")
        finding = next(f for f in result["findings"] if f.code == "unknown-team")
        self.assertIn("integrations, platform", finding.hint)
        self.assertFalse(result["ready"])

    def test_team_is_not_checked_without_a_policy(self):
        self.assertEqual(codes(check(policy=None, owning_team="backend")), [])

    def test_personal_data_in_pager_fields(self):
        cases = {
            "an e-mail address": "Export fails; write to someone.else@example.com",
            "a phone number": "Export fails; call 555-0142 for details",
            "a long number": "Export fails for account holder 123456789012",
        }
        for label, text in cases.items():
            for field in readiness.PAGER_FIELDS:
                with self.subTest(label=label, field=field):
                    result = check(**{field: text})
                    finding = next(f for f in result["findings"] if f.code == "personal-data")
                    self.assertEqual(finding.field, field)
                    self.assertIn(label, finding.message)
                    self.assertFalse(result["ready"])

    def test_international_phone_number_is_detected(self):
        self.assertIn("personal-data", codes(check(impact="Export fails; call +1 202 555 0142")))

    def test_dates_times_and_status_codes_are_not_personal_data(self):
        result = check(summary="Export fails with HTTP 503 since 2026-03-10 02:10, job 4 of 12, 1500 rows")
        self.assertNotIn("personal-data", codes(result))

    def test_contact_details_belong_in_customer_contact(self):
        self.assertEqual(codes(check(customer_contact="Night desk <night.desk@example.com>, 555-0142")), [])

    def test_severity_missing_or_invalid(self):
        for value in (None, "", "SEV1"):
            with self.subTest(value=value):
                result = check(declared_severity=value)
                self.assertIn("severity-missing", codes(result))
                self.assertFalse(result["ready"])

    def test_severity_that_does_not_page_is_a_warning(self):
        for level in ("P3", "P4"):
            with self.subTest(level=level):
                result = check(declared_severity=level)
                self.assertEqual(codes(result), ["severity-does-not-page"])
                self.assertTrue(result["ready"])

    def test_not_ready_example_reports_every_problem_at_once(self):
        result = readiness.check(helpers.example("incidents/inc-002-not-ready.json"), POLICY)
        self.assertFalse(result["ready"])
        self.assertEqual(set(codes(result)), {
            "missing-field", "missing-evidence", "vague-language", "personal-data",
            "no-observable-symptom", "timestamp-without-timezone", "timestamp-invalid", "unknown-team",
        })
        self.assertEqual((result["errors"], result["warnings"]), (10, 1))


if __name__ == "__main__":
    unittest.main()
