"""Structural tests for workflows/patient_alert_triage.n8n.json (stdlib only)."""

import json
import re
import unittest
from pathlib import Path

WORKFLOW_PATH = Path(__file__).resolve().parent.parent / "workflows" / "patient_alert_triage.n8n.json"


class TestN8nWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with WORKFLOW_PATH.open("r", encoding="utf-8") as fh:
            cls.workflow = json.load(fh)
        cls.nodes_by_name = {node["name"]: node for node in cls.workflow["nodes"]}
        cls.connections = cls.workflow["connections"]

    def test_send_and_wait_has_double_approval_type(self) -> None:
        hitl = self.nodes_by_name["Nurse HITL Send-and-Wait (15m)"]
        approval_type = hitl["parameters"]["approvalOptions"]["values"]["approvalType"]
        self.assertEqual(approval_type, "double")

    def test_all_continue_error_output_nodes_have_error_connection(self) -> None:
        for name, node in self.nodes_by_name.items():
            if node.get("onError") == "continueErrorOutput":
                main_conns = self.connections.get(name, {}).get("main", [])
                self.assertGreaterEqual(len(main_conns), 2, f"{name} missing main[1] error output")
                self.assertTrue(len(main_conns[1]) > 0, f"{name} has empty main[1] error output")

    def test_if_conditions_are_null_safe(self) -> None:
        for node in self.workflow["nodes"]:
            if node["type"] == "n8n-nodes-base.if":
                conditions = node["parameters"]["conditions"]["conditions"]
                for cond in conditions:
                    left = cond.get("leftValue", "")
                    self.assertNotIn("$json.body.", left, f"Unsafe $json.body. in {node['name']}")
                    self.assertNotIn("$json.data.", left, f"Unsafe $json.data. in {node['name']}")

    def test_manual_queue_and_dead_letter_reference_webhook_for_alert_id(self) -> None:
        for name in ("Route to Manual Triage Queue (S54)", "Dead-Letter PagerDuty Alert (S32)"):
            body_expr = self.nodes_by_name[name]["parameters"]["jsonBody"]
            self.assertIn("$('Patient Alert Webhook')", body_expr, f"{name} missing webhook reference")

    def test_s37_audit_log_node_exists(self) -> None:
        self.assertIn("S37 Audit Log", self.nodes_by_name)
        self.assertIn("Build S37 Record", self.nodes_by_name)

    def test_kill_switch_reads_env_flag_not_caller_body(self) -> None:
        ks = self.nodes_by_name["Kill-Switch ai_enabled (S54)"]
        left = ks["parameters"]["conditions"]["conditions"][0]["leftValue"]
        self.assertIn("$vars.AI_ENABLED", left)

    def test_llm_validator_enforces_deterministic_severity_floor(self) -> None:
        code = self.nodes_by_name["Validate LLM Output (S34/S62)"]["parameters"]["jsCode"]
        self.assertIn("minSeverity", code)
        self.assertIn("floor_applied", code)
        self.assertIn("sbp < 90", code)
        self.assertIn("spo2 < 90", code)

    def test_no_unguarded_unexecuted_node_item_references(self) -> None:
        pattern = re.compile(r"\$\('([^']+)'\)\.item")
        for name in ("Route to Manual Triage Queue (S54)", "S37 Audit Log"):
            expr = self.nodes_by_name[name]["parameters"]["jsonBody"]
            for match in pattern.finditer(expr):
                ref_node = match.group(1)
                if ref_node == "Patient Alert Webhook":
                    continue
                self.assertIn(
                    f"$('{ref_node}').isExecuted",
                    expr,
                    f"{name} references $('{ref_node}').item without .isExecuted guard",
                )


if __name__ == "__main__":
    unittest.main()
