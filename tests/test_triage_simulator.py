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
    def test_mask_pii_phi_redacts_covered_tokens(self) -> None:
        text = "Patient: Anna Nowak, email anna@clinic.org, +48 501 222 333, MRN-44551, ID 90010112345."
        masked, count = mask_pii_phi(text)
        self.assertNotIn("Anna Nowak", masked)
        self.assertNotIn("anna@clinic.org", masked)
        self.assertNotIn("501 222 333", masked)
        self.assertNotIn("MRN-44551", masked)
        self.assertNotIn("90010112345", masked)
        self.assertEqual(count, 5)

    def test_s54_kill_switch_routes_to_manual_fallback(self) -> None:
        payload = _valid_payload()
        payload["ai_enabled"] = False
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

    def test_s39_rejects_out_of_range_vital(self) -> None:
        payload = _valid_payload()
        payload["vitals"]["spo2_pct"] = 115
        valid, errors = validate_s39_contract(payload)
        self.assertFalse(valid)
        self.assertIn("out_of_range:spo2_pct=115.0", errors)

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


if __name__ == "__main__":
    unittest.main()
