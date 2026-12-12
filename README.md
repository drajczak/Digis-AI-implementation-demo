# Digis AI Implementation Demo — Multi-Region Patient Alert Triage (RPM)

HealthTech AI Implementation Blueprint (BPMN 2.0, 6S Governance, EU AI Act / HIPAA Discovery) + working `n8n` & Python PoC for multi-region Patient Alert Triage.

Prepared as a **Forward Deployment Strategist / Senior AI Implementation Specialist** proof-of-work demonstrating end-to-end execution from client discovery to fail-closed production orchestration.

---

## 30-Second Overview

- **Business Problem:** A global Remote Patient Monitoring (RPM) platform processes `12,000 alerts/month` across 70+ countries (30% with non-English notes), spending `8.5 min/alert` (`1,700 h/month`) on manual translation, EHR cross-checks, and routing.
- **Solution Architecture (3-Tier Protocol):**
  - **Tier 1 (Foundation):** 12-Pillar Discovery (`01_discovery_and_audit.md`) + AS-IS & TO-BE BPMN 2.0 with `BPMNDI` (`02_process_as_is.bpmn`, `03_process_to_be.bpmn`).
  - **Tier 2 (Design):** `Safety-first` 6S Orchestration Canvas (`04_canvas_state.json`, 33 components `S11–S68` + `Autonomy Dial`), baseline metrics (`05_baseline_record.md`), and Governance Report (`06_governance_report.md`).
  - **Tier 3 (PoC):** Fail-closed Python simulator (`src/triage_simulator.py`) + unit tests (`tests/test_triage_simulator.py`) + `n8n` workflow (`workflows/patient_alert_triage.n8n.json`).
- **Measured Impact (McKinsey 5-Level ROI):**
  - **Capacity Recovered:** `1,020 h/month` of Triage Nurse time (`8.5 min` -> `2.5 min/alert` at `85%` valid coverage).
  - **Hard Cash Net Savings:** `10,325 EUR/month` (conservative `25%` overtime/agency conversion minus `1,150 EUR/month` OpEx) on `24,000 EUR` CapEx (`~2.3 months` payback).

---

## TO-BE Process Flow (Safety-First HITL)

```mermaid
flowchart TD
    Start(["Patient Alert Webhook"]) --> KS{"ai_enabled == true? (S54)"}
    KS -->|"No (Kill-Switch)"| Fallback["Manual Triage Queue (S54)"]
    KS -->|"Yes"| S39["Mask PII/PHI & Validate S39"]
    S39 --> S39GW{"S39 Contract Valid?"}
    S39GW -->|"No (Missing/NaN)"| Fallback
    S39GW -->|"Yes"| LLM["AI Triage & Translation (VPC LLM)"]
    LLM -->|"API Error"| Fallback
    LLM --> HITL["Blocking HITL: Nurse Approve (PT15M SLA)"]
    HITL -->|"SLA Timeout 15m"| Dir["Clinical Director Escalation (S53, PT10M)"]
    HITL -->|"Approved"| EHR["Write EHR & S37 Audit Log"]
    HITL -->|"Rejected"| Rework["Manual Rework Queue"]
```

---

## How to Import / Configure

### 1. Run Python Fail-Closed Simulator & Tests
```bash
python3 -m unittest discover -s tests -v
```

### 2. Import n8n Workflow (`workflows/patient_alert_triage.n8n.json`)
1. Open your self-hosted `n8n` instance -> **Workflows** -> **Import from File** -> select `workflows/patient_alert_triage.n8n.json`.
2. Configure **Header Auth** credentials on the `Patient Alert Webhook` node.
3. Set environment variables in `n8n`:
   - `VPC_LLM_TRIAGE_ENDPOINT`
   - `TRIAGE_NURSE_EMAIL`
   - `EHR_AUDIT_ENDPOINT`
   - `MANUAL_QUEUE_ENDPOINT`

### 3. Validate Blueprint Integrity
All `01`–`06` artifacts and BPMN 2.0 XML files pass the deterministic `validate_canvas.py` gate (`5 DR` + `9 CC` checks) and an isolated Phase 3.5 Red-Team audit.

---

## Known Limitations

- **Regex PII/PHI Masking (PoC Scope):** `src/triage_simulator.py` and the `n8n` Code node redact structured patterns (emails, phones, MRNs, 11-digit/SSN IDs, and `Patient: <Name>` prefixes). Production deployment requires a regional clinical NER model (e.g., Presidio/spaCy in VPC) for unstructured free-text names and addresses.
- **Simulated External Endpoints:** EHR commit, VPC LLM inference, and PagerDuty escalation endpoints are parameterized via environment variables for safe local testing without live PHI.
- **EU AI Act Classification:** Classified as `High-Risk` (medical triage support); production rollout requires a formal AI Impact Assessment and clinical validation prior to the 2 August 2026 enforcement date.

---

## Author & License

- **Author:** Dominik Rajczak ([GitHub](https://github.com/drajczak))
- **License:** MIT (see `LICENSE`)
- **Methodology Attribution:** *Adapted from Pascal Bornet's 3-tier & 6S model (The Human-Agent Orchestrator, 2026)* and *McKinsey QuantumBlack 5-Level ROI*.
