"""Unit tests for the fail-closed patient alert triage simulator."""

import math
import unittest
from src.triage_simulator import mask_pii_phi, process_alert, validate_s39_contract


def _valid_payload() -> dict:
    return {
        "alert_id": "ALT-9001",
        "ai_enabled": True,
        "patient_pseudo_id": "PAT-PL-88412",
        "region_code": "PL",
        "timestamp_utc": "2026-12-12T12:00:00Z",
        "vitals": {
            "heart_rate_bpm": 124,
            "spo2_pct": 88,
            "systolic_bp_mmhg": 140,
        },
        "note": "Patient: Jan Kowalski, email jan.kowalski@example.com, tel +48 600 123 456, MRN-99812 reports dyspnea.",
    }


class TestTriageSimulator(unittest.TestCase):
    def test_mask_pii_phi_redacts_covered_tokens_and_national_id_label(self) -> None:
        text = "Patient: Anna Nowak, email anna@clinic.org, +48 501 222 333, MRN-44551, ID 90010112345."
        masked, count = mask_pii_phi(text)
        self.assertIn("[PATIENT_NAME]", masked)
        self.assertIn("[EMAIL]", masked)
        self.assertIn("[PHONE]", masked)
        self.assertIn("[MRN]", masked)
        self.assertIn("[NATIONAL_ID]", masked)
        self.assertNotIn("90010112345", masked)
        self.assertEqual(count, 5)

    def test_mask_pii_phi_redacts_unicode_names(self) -> None:
        text = "Patient: Łukasz Wójcik reports chest tightness."
        masked, count = mask_pii_phi(text)
        self.assertNotIn("Łukasz Wójcik", masked)
        self.assertIn("[PATIENT_NAME]", masked)
        self.assertEqual(count, 1)

    def test_s54_kill_switch_routes_to_manual_fallback_when_false_or_missing(self) -> None:
        for flag in (False, None, "true"):
            payload = _valid_payload()
            if flag is None:
                del payload["ai_enabled"]
            else:
                payload["ai_enabled"] = flag
            result = process_alert(payload)
            self.assertEqual(result["route"], "MANUAL_FALLBACK")
            self.assertEqual(result["reason"], "S54_KILL_SWITCH_ACTIVE")
            self.assertEqual(result["default_state"], "PAUSE")

    def test_s39_rejects_nan_and_missing_vitals_fail_closed(self) -> None:
        payload = _valid_payload()
        payload["vitals"]["spo2_pct"] = math.nan
        valid, errors = validate_s39_contract(payload)
        self.assertFalse(valid)
        self.assertIn("missing_or_nan:spo2_pct", errors)

        result = process_alert(payload)
        self.assertEqual(result["route"], "MANUAL_FALLBACK")
        self.assertEqual(result["reason"], "S39_CONTRACT_FAILED")

    def test_s39_rejects_bool_and_empty_string_vitals(self) -> None:
        payload = _valid_payload()
        payload["vitals"]["heart_rate_bpm"] = True
        payload["vitals"]["systolic_bp_mmhg"] = ""
        valid, errors = validate_s39_contract(payload)
        self.assertFalse(valid)
        self.assertIn("missing_or_nan:heart_rate_bpm", errors)
        self.assertIn("missing_or_nan:systolic_bp_mmhg", errors)

    def test_s39_rejects_out_of_range_vital(self) -> None:
        payload = _valid_payload()
        payload["vitals"]["spo2_pct"] = 115
        valid, errors = validate_s39_contract(payload)
        self.assertFalse(valid)
        self.assertIn("out_of_range:spo2_pct=115.0", errors)

    def test_s39_rejects_missing_timestamp_and_bad_region(self) -> None:
        payload = _valid_payload()
        payload["timestamp_utc"] = ""
        payload["region_code"] = "POL"
        valid, errors = validate_s39_contract(payload)
        self.assertFalse(valid)
        self.assertIn("missing_or_empty:timestamp_utc", errors)
        self.assertIn("invalid:region_code", errors)

    def test_severity_tiers_low_medium_high_critical(self) -> None:
        cases = [
            ({"heart_rate_bpm": 72, "spo2_pct": 98, "systolic_bp_mmhg": 120}, "LOW"),
            ({"heart_rate_bpm": 98, "spo2_pct": 96, "systolic_bp_mmhg": 130}, "MEDIUM"),
            ({"heart_rate_bpm": 115, "spo2_pct": 94, "systolic_bp_mmhg": 140}, "HIGH"),
            ({"heart_rate_bpm": 124, "spo2_pct": 88, "systolic_bp_mmhg": 140}, "CRITICAL"),
        ]
        for vitals, expected in cases:
            payload = _valid_payload()
            payload["vitals"] = vitals
            result = process_alert(payload)
            self.assertEqual(result["severity"], expected)

    def test_critical_alert_routes_to_hitl_with_masked_note(self) -> None:
        payload = _valid_payload()
        result = process_alert(payload)
        self.assertEqual(result["route"], "HITL_APPROVAL_QUEUE")
        self.assertTrue(result["requires_hitl"])
        self.assertEqual(result["hitl_sla_minutes"], 15)
        self.assertEqual(result["severity"], "CRITICAL")
        self.assertNotIn("Jan Kowalski", result["masked_note"])
        self.assertNotIn("jan.kowalski@example.com", result["masked_note"])
        self.assertTrue(result["audit_s37"]["s39_valid"])
        self.assertGreaterEqual(result["audit_s37"]["pii_redacted_count"], 4)

    def test_s39_rejects_invalid_iso8601_timestamp(self) -> None:
        payload = _valid_payload()
        payload["timestamp_utc"] = "abc"
        valid, errors = validate_s39_contract(payload)
        self.assertFalse(valid)
        self.assertIn("invalid:timestamp_utc", errors)

    def test_severity_sbp_88_with_normal_hr_and_spo2_is_high(self) -> None:
        payload = _valid_payload()
        payload["vitals"] = {"heart_rate_bpm": 72, "spo2_pct": 98, "systolic_bp_mmhg": 88}
        result = process_alert(payload)
        self.assertEqual(result["severity"], "HIGH")

    def test_empty_note_handled_cleanly(self) -> None:
        payload = _valid_payload()
        payload["note"] = ""
        result = process_alert(payload)
        self.assertEqual(result["route"], "HITL_APPROVAL_QUEUE")
        self.assertEqual(result["masked_note"], "")
        self.assertEqual(result["audit_s37"]["pii_redacted_count"], 0)


if __name__ == "__main__":
    unittest.main()
