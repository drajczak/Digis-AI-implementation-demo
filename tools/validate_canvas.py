#!/usr/bin/env python3
"""Deep Validator for AI Implementation Blueprint (6S Canvas + BPMN 2.0 + n8n + Repo).

Validates:
1. Full 33-component 6S Canvas schema (S11–S68) + Autonomy Dial + enums + measurability.
2. 5 Deployment Readiness (DR) checks & 9 Cross-Layer Consistency (CC) checks.
3. Deep BPMN 2.0 XML & BPMNDI layout integrity (typed boundary events, cross-pool ban, lanes).
4. Optional Tier-3 n8n workflow JSON linting & directory Markdown/SVG/overclaim auditing.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from bpmn_validator import inspect_bpmn
from n8n_and_repo_validator import (
    inspect_directory,
    inspect_n8n_workflow,
    is_n8n_workflow_json,
)

REQUIRED_6S_FIELDS: dict[str, tuple[str, ...]] = {
    "S1_source": ("S11_intent", "S12_core_value", "S13_human_team", "S14_atrophy_risks"),
    "S2_success": ("S21_outcome", "S22_audience", "S23_context", "S24_quality_bar", "S25_business_target"),
    "S3_safety": (
        "S31_named_owner",
        "S32_constraints",
        "S33_safety_bar",
        "S34_validation_checklist",
        "S35_explainability",
        "S36_tech_vs_human_gate",
        "S37_decision_log",
        "S38_access_scope",
        "S39_input_contract",
        "S3A_retirement_criteria",
    ),
    "S4_steering": ("S41_decision_rights", "S42_dependencies", "autonomy_level"),
    "S5_switch": ("S51_exception_table", "S52_default_state", "S53_secondary_escalation", "S54_manual_fallback"),
    "S6_sharpen": (
        "S61_spot_check",
        "S62_automated_validation",
        "S63_expert_review",
        "S64_post_incident",
        "S65_drift_monitor",
        "S66_human_layer_index",
        "S67_governance_metrics",
        "S68_business_indicator",
    ),
}

ENUM_RULES: dict[tuple[str, ...], set[str]] = {
    ("metadata", "deployment_stage"): {"new design", "operating system", "post-incident review"},
    ("metadata", "complexity"): {"solo operator", "hybrid team", "multi-agent system"},
    ("discovery", "eu_ai_act_risk"): {"prohibited", "high", "limited", "minimal"},
    ("discovery", "impact_feasibility_quadrant"): {"quick_win", "strategic_bet", "low_priority", "reject"},
    ("layers_6s", "S4_steering", "autonomy_level"): {
        "human_in_the_loop",
        "structured_autonomy",
        "supervised_autonomy",
        "full_autonomy_with_monitoring",
    },
    ("layers_6s", "S5_switch", "S52_default_state"): {"PAUSE", "CONTINUE WITH FLAG", "PARTIAL DELIVERY"},
}

PLACEHOLDER_TOKENS = {"todo", "tbd", "n/a", "...", "brak", "uzupełnić", "fill in"}
NUMERIC_RE = re.compile(r"\d")
SLA_TIME_RE = re.compile(r"\b\d+\s*(?:s|sec|sek|m|min|minut\w*|h|hr|hours?|godz\w*|d|days?|dni)\b", re.IGNORECASE)
INPUT_FAILURE_RE = re.compile(
    r"\b(?:reject\w*|odrzuc\w*|pause|wstrzym\w*|fallback|error|bł[aą]d\w*|missing|brak\w*|nan|invalid|niepoprawn\w*|queue|kolejk\w*|400|422)\b",
    re.IGNORECASE,
)


def _as_text(val: object) -> str:
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, (list, dict)):
        return json.dumps(val, ensure_ascii=False) if val else ""
    return "" if val is None else str(val).strip()


def _non_empty(val: object) -> bool:
    txt = _as_text(val)
    return bool(txt) and txt.lower() not in PLACEHOLDER_TOKENS


def _get_nested(data: dict, path: tuple[str, ...]) -> object:
    cur: object = data
    for key in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def validate_schema_and_measurability(canvas: dict) -> list[str]:
    """Validate all 33 Sxx fields, metadata/discovery/bpmn sections, enums, and measurable thresholds."""
    errors: list[str] = []
    meta = canvas.get("metadata") or {}
    for req_meta in ("workflow_name", "named_owner", "industry", "deployment_stage", "complexity"):
        if not _non_empty(meta.get(req_meta)):
            errors.append(f"SCHEMA: metadata.{req_meta} is missing or placeholder.")

    layers = canvas.get("layers_6s") or {}
    for layer_key, field_names in REQUIRED_6S_FIELDS.items():
        layer_obj = layers.get(layer_key)
        if not isinstance(layer_obj, dict):
            errors.append(f"SCHEMA: missing layers_6s.{layer_key} object.")
            continue
        for fname in field_names:
            if not _non_empty(layer_obj.get(fname)):
                errors.append(f"SCHEMA: layers_6s.{layer_key}.{fname} is missing, empty, or placeholder.")

    for path, allowed in ENUM_RULES.items():
        val = _get_nested(canvas, path)
        if val not in allowed:
            dotted = ".".join(path)
            errors.append(f"SCHEMA: {dotted}='{val}' must be one of {sorted(allowed)}.")

    # Enforce measurable thresholds (ban vague prose on KPI/Safety/Drift/SLA/Contract fields)
    measurable_paths = (
        ("layers_6s", "S2_success", "S25_business_target"),
        ("layers_6s", "S3_safety", "S33_safety_bar"),
        ("layers_6s", "S6_sharpen", "S65_drift_monitor"),
        ("layers_6s", "S6_sharpen", "S68_business_indicator"),
    )
    for mpath in measurable_paths:
        txt = _as_text(_get_nested(canvas, mpath))
        if txt and not NUMERIC_RE.search(txt):
            errors.append(f"MEASURABILITY: {mpath[-1]} lacks numeric threshold/KPI ('{txt[:60]}').")

    for spath in (
        ("layers_6s", "S5_switch", "S51_exception_table"),
        ("layers_6s", "S5_switch", "S53_secondary_escalation"),
    ):
        txt = _as_text(_get_nested(canvas, spath))
        if txt and not SLA_TIME_RE.search(txt):
            errors.append(f"MEASURABILITY: {spath[-1]} lacks explicit SLA response time (e.g. '15 min', '4h').")

    s39_txt = _as_text(_get_nested(canvas, ("layers_6s", "S3_safety", "S39_input_contract")))
    if s39_txt and not INPUT_FAILURE_RE.search(s39_txt):
        errors.append(
            "MEASURABILITY: S39_input_contract must define behavior on missing/invalid/NaN inputs (e.g. PAUSE/reject/fallback)."
        )

    return errors


def run_dr_checks(canvas: dict) -> list[tuple[str, bool, str]]:
    """Run 5 Deployment Readiness (DR) checks."""
    meta = canvas.get("metadata", {})
    layers = canvas.get("layers_6s", {})
    s1 = layers.get("S1_source", {})
    s2 = layers.get("S2_success", {})
    s3 = layers.get("S3_safety", {})
    s5 = layers.get("S5_switch", {})
    s6 = layers.get("S6_sharpen", {})

    return [
        (
            "DR-1 Foundation & Intent",
            _non_empty(s1.get("S11_intent")) and _non_empty(s2.get("S21_outcome")),
            "S11_intent and S21_outcome must be non-empty.",
        ),
        (
            "DR-2 Named Accountability",
            _non_empty(meta.get("named_owner")) and _non_empty(s3.get("S31_named_owner")),
            "Both metadata.named_owner and S31_named_owner must be specified.",
        ),
        (
            "DR-3 Safety & Access Scope",
            _non_empty(s3.get("S32_constraints")) and _non_empty(s3.get("S38_access_scope")),
            "S32_constraints and S38_access_scope (least privilege) must be defined.",
        ),
        (
            "DR-4 Exception & Manual Fallback",
            _non_empty(s5.get("S51_exception_table"))
            and SLA_TIME_RE.search(_as_text(s5.get("S51_exception_table"))) is not None
            and _non_empty(s5.get("S54_manual_fallback")),
            "S51_exception_table (with SLA time) and S54_manual_fallback must be defined.",
        ),
        (
            "DR-5 Drift & Outcome Monitoring",
            _non_empty(s6.get("S65_drift_monitor"))
            and NUMERIC_RE.search(_as_text(s6.get("S65_drift_monitor"))) is not None
            and _non_empty(s6.get("S68_business_indicator")),
            "S65_drift_monitor (numeric threshold) and S68_business_indicator must be defined.",
        ),
    ]


def run_cc_checks(canvas: dict, as_is: dict | None, to_be: dict | None) -> list[tuple[str, bool, str]]:
    """Run 9 Cross-Layer Consistency (CC) checks."""
    disc = canvas.get("discovery", {})
    layers = canvas.get("layers_6s", {})
    s1 = layers.get("S1_source", {})
    s2 = layers.get("S2_success", {})
    s3 = layers.get("S3_safety", {})
    s4 = layers.get("S4_steering", {})
    s5 = layers.get("S5_switch", {})
    s6 = layers.get("S6_sharpen", {})

    risk = disc.get("eu_ai_act_risk", "minimal")
    autonomy = s4.get("autonomy_level", "")
    to_be_counts = to_be.get("counts", {}) if to_be else {}

    return [
        (
            "CC-1 Human Atrophy vs Human Layer Index",
            _non_empty(s1.get("S14_atrophy_risks")) and _non_empty(s6.get("S66_human_layer_index")),
            "S14_atrophy_risks must pair with S66_human_layer_index monitoring.",
        ),
        (
            "CC-2 Business Target vs Outcome Indicator",
            _non_empty(s2.get("S25_business_target"))
            and NUMERIC_RE.search(_as_text(s2.get("S25_business_target"))) is not None
            and _non_empty(s6.get("S68_business_indicator")),
            "S25_business_target (numeric) must be tracked by S68_business_indicator.",
        ),
        (
            "CC-3 Quality Bar vs Automated Validation",
            _non_empty(s2.get("S24_quality_bar")) and _non_empty(s6.get("S62_automated_validation")),
            "S24_quality_bar examples must map to S62_automated_validation.",
        ),
        (
            "CC-4 Safety Gates vs Decision Rights",
            _non_empty(s3.get("S36_tech_vs_human_gate")) and _non_empty(s4.get("S41_decision_rights")),
            "S36_tech_vs_human_gate must align with S41_decision_rights.",
        ),
        (
            "CC-5 High-Risk EU AI Act vs Autonomy",
            risk != "prohibited" and not (risk == "high" and autonomy == "full_autonomy_with_monitoring"),
            "Prohibited AI practices are banned; high-risk EU AI Act systems cannot use full_autonomy_with_monitoring.",
        ),
        (
            "CC-6 Default State & Secondary Escalation",
            s5.get("S52_default_state") in {"PAUSE", "CONTINUE WITH FLAG", "PARTIAL DELIVERY"}
            and _non_empty(s5.get("S53_secondary_escalation")),
            "S52_default_state must be valid and paired with S53_secondary_escalation.",
        ),
        (
            "CC-7 Input Contract vs Dependencies",
            _non_empty(s3.get("S39_input_contract")) and _non_empty(s4.get("S42_dependencies")),
            "S39_input_contract must align with S42_dependencies (upstream/downstream).",
        ),
        (
            "CC-8 BPMN AS-IS & TO-BE Structural & BPMNDI Integrity",
            (as_is is None or (as_is["valid_xml"] and not as_is["errors"]))
            and (to_be is None or (to_be["valid_xml"] and not to_be["errors"])),
            "AS-IS and TO-BE BPMN files must pass XML, BPMNDI, cross-pool, and typed boundaryEvent checks.",
        ),
        (
            "CC-9 TO-BE BPMN HITL & Exception Alignment",
            to_be is None
            or (
                (autonomy == "full_autonomy_with_monitoring" or to_be_counts.get("userTask", 0) > 0)
                and (not _non_empty(s5.get("S51_exception_table")) or to_be_counts.get("boundaryEvent", 0) > 0)
            ),
            "TO-BE BPMN must include <bpmn:userTask> for HITL and <bpmn:boundaryEvent> covering S51 exceptions.",
        ),
    ]


def _discover_dir_artifacts(
    root_dir: Path,
    canvas_path: Path | None,
    as_is_path: Path | None,
    to_be_path: Path | None,
    n8n_paths: list[Path],
) -> tuple[Path | None, Path | None, Path | None, list[Path]]:
    found_canvas = canvas_path
    if found_canvas is None:
        matches = sorted(root_dir.rglob("*canvas_state*.json"))
        found_canvas = matches[0] if matches else None

    found_as_is = as_is_path
    if found_as_is is None:
        matches = sorted(root_dir.rglob("*as_is*.bpmn"))
        found_as_is = matches[0] if matches else None

    found_to_be = to_be_path
    if found_to_be is None:
        matches = sorted(root_dir.rglob("*to_be*.bpmn"))
        found_to_be = matches[0] if matches else None

    discovered_n8n = list(n8n_paths)
    if not discovered_n8n:
        for jpath in sorted(root_dir.rglob("*.json")):
            if found_canvas and jpath.resolve() == found_canvas.resolve():
                continue
            if ".git" in jpath.parts or "node_modules" in jpath.parts or jpath.name.endswith(".schema.json"):
                continue
            try:
                parsed = json.loads(jpath.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if is_n8n_workflow_json(parsed):
                discovered_n8n.append(jpath)

    return found_canvas, found_as_is, found_to_be, discovered_n8n


def validate_blueprint(
    canvas_path: Path | None = None,
    as_is_path: Path | None = None,
    to_be_path: Path | None = None,
    root_dir: Path | None = None,
    n8n_paths: list[Path] | None = None,
    strict: bool = False,
) -> dict:
    """Run all deterministic blueprint checks and return an immutable report dictionary."""
    resolved_n8n = list(n8n_paths or [])
    if root_dir is not None:
        canvas_path, as_is_path, to_be_path, resolved_n8n = _discover_dir_artifacts(
            root_dir, canvas_path, as_is_path, to_be_path, resolved_n8n
        )

    errors: list[str] = []
    warnings: list[str] = []
    dr_results: list[tuple[str, bool, str]] = []
    cc_results: list[tuple[str, bool, str]] = []

    if canvas_path is None or not canvas_path.exists():
        errors.append(f"Canvas JSON not found: {canvas_path}")
        canvas: dict = {}
    else:
        try:
            canvas = json.loads(canvas_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in {canvas_path.name}: {exc}")
            canvas = {}

    as_is = inspect_bpmn(as_is_path, is_to_be=False) if as_is_path else None
    to_be = inspect_bpmn(to_be_path, is_to_be=True) if to_be_path else None

    for label, b_res in (("AS-IS", as_is), ("TO-BE", to_be)):
        if b_res:
            errors.extend(f"[BPMN {label}] {e}" for e in b_res["errors"])
            warnings.extend(f"[BPMN {label}] {w}" for w in b_res["warnings"])

    if canvas:
        errors.extend(validate_schema_and_measurability(canvas))
        dr_results = run_dr_checks(canvas)
        cc_results = run_cc_checks(canvas, as_is, to_be)
        for name, ok, msg in (*dr_results, *cc_results):
            if not ok:
                errors.append(f"{name}: {msg}")

    for wf_path in resolved_n8n:
        wf_res = inspect_n8n_workflow(wf_path)
        errors.extend(f"[N8N] {e}" for e in wf_res["errors"])
        warnings.extend(f"[N8N] {w}" for w in wf_res["warnings"])

    if root_dir is not None and root_dir.exists():
        dir_res = inspect_directory(root_dir)
        errors.extend(f"[REPO] {e}" for e in dir_res["errors"])
        warnings.extend(f"[REPO] {w}" for w in dir_res["warnings"])

    passed = len(errors) == 0 and (not strict or len(warnings) == 0)
    return {
        "passed": passed,
        "dr_results": dr_results,
        "cc_results": cc_results,
        "errors": errors,
        "warnings": warnings,
    }


def _print_human_report(report: dict) -> None:
    if report["dr_results"]:
        print("=== DEPLOYMENT READINESS (DR: 5 checks) ===")
        for name, ok, msg in report["dr_results"]:
            print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f" -> {msg}"))

    if report["cc_results"]:
        print("\n=== CROSS-LAYER CONSISTENCY (CC: 9 checks) ===")
        for name, ok, msg in report["cc_results"]:
            print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f" -> {msg}"))

    if report["errors"]:
        print(f"\n=== BLOCKING ERRORS ({len(report['errors'])}) ===")
        for err in report["errors"]:
            print(f"  [ERROR] {err}")

    if report["warnings"]:
        print(f"\n=== AUDIT WARNINGS FOR PHASE 3.5 RED-TEAM ({len(report['warnings'])}) ===")
        for warn in report["warnings"]:
            print(f"  [WARN]  {warn}")

    verdict = "PASS" if report["passed"] else "FAIL"
    print(f"\nOVERALL: {verdict} (errors={len(report['errors'])}, warnings={len(report['warnings'])})")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate 6S Canvas JSON, BPMN 2.0 XML, n8n JSON, and Repo docs.")
    parser.add_argument("--canvas", type=Path, default=None, help="Path to 04_canvas_state.json")
    parser.add_argument("--as-is", type=Path, default=None, help="Path to 02_process_as_is.bpmn")
    parser.add_argument("--to-be", type=Path, default=None, help="Path to 03_process_to_be.bpmn")
    parser.add_argument("--dir", type=Path, default=None, help="Blueprint/repo directory to auto-discover & scan")
    parser.add_argument("--n8n", type=Path, nargs="*", default=None, help="Optional Tier-3 n8n workflow JSON(s)")
    parser.add_argument("--strict", action="store_true", help="Fail with exit code 2 if any warnings are present")
    parser.add_argument("--json", action="store_true", help="Output structured JSON report")
    args = parser.parse_args()

    if args.canvas is None and args.dir is None:
        parser.error("Provide at least --canvas <path> or --dir <blueprint_dir>.")

    report = validate_blueprint(
        canvas_path=args.canvas,
        as_is_path=args.as_is,
        to_be_path=args.to_be,
        root_dir=args.dir,
        n8n_paths=args.n8n,
        strict=args.strict,
    )
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        _print_human_report(report)
    return 0 if report["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
