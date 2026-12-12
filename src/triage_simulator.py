"""Fail-closed patient alert triage simulator (Tier 3 PoC).

Implements S54 kill-switch, S39 input contract validation, regex-based PII/PHI
masking (with Unicode name support), deterministic vital-sign triage, and S37
audit record generation.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any

VITAL_BOUNDS: dict[str, tuple[float, float]] = {
    "heart_rate_bpm": (20.0, 250.0),
    "spo2_pct": (40.0, 100.0),
    "systolic_bp_mmhg": (50.0, 260.0),
}

_UPPER = "A-ZÀ-ÖØ-ÞĀ-Ž"
_LOWER = "a-zà-öø-ÿā-ž"

# Order matters: [NATIONAL_ID] must run before [PHONE] so 11-digit IDs (e.g. PESEL)
# are not misclassified as phone numbers.
PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("[EMAIL]", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("[MRN]", re.compile(r"\bMRN[:\s#-]*[A-Z0-9-]{4,16}\b", re.IGNORECASE)),
    ("[NATIONAL_ID]", re.compile(r"\b(?:\d{3}-\d{2}-\d{4}|\d{11})\b")),
    ("[PHONE]", re.compile(r"(?<!\d)(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,4}\)?[\s-]?)\d{3}[\s-]?\d{3,4}(?!\d)")),
    (
        "[PATIENT_NAME]",
        re.compile(rf"(?<=Patient:\s)[{_UPPER}][{_LOWER}'-]+(?:\s+[{_UPPER}][{_LOWER}'-]+)+"),
    ),
)


def mask_pii_phi(text: str) -> tuple[str, int]:
    """Redact regex-covered PII/PHI tokens from a patient note.

    Returns the masked string and the count of replaced spans.
    """
    if not text:
        return "", 0

    masked = text
    redacted_count = 0
    for token, pattern in PII_PATTERNS:
        masked, hits = pattern.subn(token, masked)
        redacted_count += hits
    return masked, redacted_count


def _is_valid_number(value: Any) -> bool:
    """Return True if value is a finite int or float (excluding booleans)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


def validate_s39_contract(payload: dict[str, Any]) -> tuple[bool, list[str]]:
    """Validate incoming RPM alert against the fail-closed S39 input contract."""
    errors: list[str] = []

    if not isinstance(payload.get("patient_pseudo_id"), str) or not payload["patient_pseudo_id"].strip():
        errors.append("missing_or_empty:patient_pseudo_id")

    region = payload.get("region_code")
    if not isinstance(region, str) or len(region.strip()) != 2 or not region.strip().isalpha():
        errors.append("invalid:region_code")

    ts_raw = payload.get("timestamp_utc")
    if not isinstance(ts_raw, str) or not ts_raw.strip():
        errors.append("missing_or_empty:timestamp_utc")
    else:
        try:
            datetime.fromisoformat(ts_raw.strip().replace("Z", "+00:00"))
        except ValueError:
            errors.append("invalid:timestamp_utc")

    vitals = payload.get("vitals")
    if not isinstance(vitals, dict):
        errors.append("missing_or_invalid:vitals")
        return False, errors

    for field, (low, high) in VITAL_BOUNDS.items():
        val = vitals.get(field)
        if not _is_valid_number(val):
            errors.append(f"missing_or_nan:{field}")
            continue
        numeric = float(val)
        if numeric < low or numeric > high:
            errors.append(f"out_of_range:{field}={numeric}")

    return len(errors) == 0, errors


def _determine_severity(vitals: dict[str, float]) -> str:
    """Compute baseline clinical severity from validated vitals.

    Note: Thresholds are simplified and inspired by NEWS2 for PoC demonstration;
    they are not clinically validated.
    """
    spo2 = float(vitals["spo2_pct"])
    hr = float(vitals["heart_rate_bpm"])
    sbp = float(vitals["systolic_bp_mmhg"])

    if spo2 < 90.0 or hr > 130.0 or hr < 40.0 or sbp < 85.0 or sbp > 200.0:
        return "CRITICAL"
    if spo2 < 93.0 or hr > 110.0 or sbp < 90.0 or sbp > 170.0:
        return "HIGH"
    if spo2 < 95.0 or hr > 95.0 or sbp > 145.0:
        return "MEDIUM"
    return "LOW"


def process_alert(payload: dict[str, Any]) -> dict[str, Any]:
    """Run S54 kill-switch, S39 validation, PII masking, and HITL draft generation."""
    alert_id = str(payload.get("alert_id") or "unknown")
    processed_at = datetime.now(timezone.utc).isoformat()

    if payload.get("ai_enabled") is not True:
        return {
            "alert_id": alert_id,
            "route": "MANUAL_FALLBACK",
            "reason": "S54_KILL_SWITCH_ACTIVE",
            "requires_hitl": True,
            "default_state": "PAUSE",
            "audit_s37": {
                "timestamp_utc": processed_at,
                "s39_valid": None,
                "pii_redacted_count": 0,
                "ai_severity": None,
            },
        }

    s39_valid, s39_errors = validate_s39_contract(payload)
    if not s39_valid:
        return {
            "alert_id": alert_id,
            "route": "MANUAL_FALLBACK",
            "reason": "S39_CONTRACT_FAILED",
            "errors": s39_errors,
            "requires_hitl": True,
            "default_state": "PAUSE",
            "audit_s37": {
                "timestamp_utc": processed_at,
                "s39_valid": False,
                "pii_redacted_count": 0,
                "ai_severity": None,
            },
        }

    raw_note = str(payload.get("note") or "")
    masked_note, redacted_count = mask_pii_phi(raw_note)
    severity = _determine_severity(payload["vitals"])

    return {
        "alert_id": alert_id,
        "route": "HITL_APPROVAL_QUEUE",
        "requires_hitl": True,
        "hitl_sla_minutes": 15,
        "escalation_target_s53": "On-Call Clinical Director (10 min SLA)",
        "default_state": "PAUSE",
        "severity": severity,
        "masked_note": masked_note,
        "audit_s37": {
            "timestamp_utc": processed_at,
            "s39_valid": True,
            "pii_redacted_count": redacted_count,
            "ai_severity": severity,
        },
    }
