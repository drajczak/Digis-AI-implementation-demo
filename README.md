# Digis AI Implementation Demo — Multi-Region Patient Alert Triage (RPM)

[![CI](https://github.com/drajczak/Digis-AI-implementation-demo/actions/workflows/ci.yml/badge.svg)](https://github.com/drajczak/Digis-AI-implementation-demo/actions/workflows/ci.yml)

HealthTech AI Implementation Blueprint (BPMN 2.0, 6S Governance, EU MDR / EU AI Act / HIPAA / GDPR Discovery) + working `n8n` & Python PoC for multi-region Patient Alert Triage.

Prepared as a **Forward Deployment Strategist / Senior AI Implementation Specialist** proof-of-work demonstrating end-to-end execution: **customizing an existing enterprise Remote Patient Monitoring (RPM) platform** by plugging into the client's live alert stream and EHR (via **HL7 FHIR** in production) rather than replacing core systems.

> **TL;DR for reviewers:** Triage nurses spend ~1,700 hours/month manually translating foreign-language patient alerts, checking records, and routing escalations. This project uses AI to translate and pre-triage incoming alerts, while a nurse always reviews and approves the draft before anything is written to the EHR—and any missing data, error, or kill-switch toggle fails safe into a manual nurse queue. The repo includes a working n8n workflow, a Python fail-closed simulator, and 20 automated tests. For a quick executive summary, see the [Pitch Deck (PDF)](docs/Digis_AI_Implementation_Pitch_Deck.pdf).

---

## 30-Second Overview

- **Business Problem:** A global Remote Patient Monitoring (RPM) platform processes `12,000 alerts/month` across 70+ countries (30% with non-English notes), spending `8.5 min/alert` (`1,700 h/month`) on manual translation, EHR cross-checks, and routing.
- **Solution Architecture (3-Tier Protocol):**
  - **Tier 1 (Foundation):** 12-Pillar Discovery ([01_discovery_and_audit.md](docs/blueprint/01_discovery_and_audit.md)) + AS-IS & TO-BE BPMN 2.0 with `BPMNDI` ([02_process_as_is.bpmn](docs/blueprint/02_process_as_is.bpmn), [03_process_to_be.bpmn](docs/blueprint/03_process_to_be.bpmn)).
  - **Tier 2 (Design):** `Safety-first` 6S Orchestration Canvas ([04_canvas_state.json](docs/blueprint/04_canvas_state.json), 33 components `S11–S68` + `Autonomy Dial`), baseline metrics ([05_baseline_record.md](docs/blueprint/05_baseline_record.md)), Governance Report ([06_governance_report.md](docs/blueprint/06_governance_report.md)), 14-week MoSCoW Delivery Roadmap ([07_roadmap.md](docs/blueprint/07_roadmap.md)), and Red-Team Review ([08_red_team_review.md](docs/blueprint/08_red_team_review.md)).
  - **Tier 3 (PoC):** Fail-closed Python simulator ([src/triage_simulator.py](src/triage_simulator.py)) + 20 unit tests ([tests/test_triage_simulator.py](tests/test_triage_simulator.py), [tests/test_n8n_workflow.py](tests/test_n8n_workflow.py)) + `n8n` workflow ([workflows/patient_alert_triage.n8n.json](workflows/patient_alert_triage.n8n.json)).
- **Target / Estimated Impact (McKinsey 5-Level ROI):**
  - **Capacity Recovered:** `1,020 h/month` of Triage Nurse time (`8.5 min` -> `2.5 min/alert`, `-70%` on AI-handled alerts; `-60%` overall from `1,700 h` to `~680 h` at `85%` valid `S39` coverage).
  - **Estimated Net Savings (Capacity -> 25% Overtime/Agency Conversion):** `10,325 EUR/month` (`1,020 h × 45 EUR/h × 25% = 11,475 EUR` gross minus `1,150 EUR/month` OpEx) on `24,000 EUR` Stages 1–2 CapEx (`~2.3 months` payback). Conservative sensitivity (`85% × 88%` nurse acceptance): `~898 h/month`, `~8,950 EUR/month` est. net savings, `~2.7 months` payback. *Capacity recovered is not treated as direct cash.*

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
    LLM -->|"API Error / Invalid JSON"| Fallback
    LLM --> HITL["Blocking HITL: Nurse Approve (PT15M SLA)"]
    HITL -->|"SLA Timeout 15m"| Dir["Clinical Director Escalation (S53, PT10M)"]
    HITL -->|"Approved"| EHR["Write EHR & S37 Audit Log"]
    HITL -->|"Rejected"| Rework["Manual Rework Queue"]
```

### n8n Workflow Canvas (`workflows/patient_alert_triage.n8n.json`)

1. **Guardrails, S39 Contract & Blocking HITL**
   ![n8n Guardrails and HITL](docs/assets/n8n-01-guardrails-hitl.jpg)
2. **Clinical Escalation (S53), Manual Queue & S37 Audit Log**
   ![n8n Escalation and S37 Audit](docs/assets/n8n-02-escalation-audit.jpg)
3. **Fail-Closed Fallback Reason Tagging (`Set Reason: ...`)**
   ![n8n Fallback Reasons](docs/assets/n8n-03-fallback-reasons.jpg)

---

## 6S Governance Map (`S11–S68` Summary)

Full 33-field specification is stored in [docs/blueprint/04_canvas_state.json](docs/blueprint/04_canvas_state.json):

| Layer | Key Controls |
|---|---|
| **S1 Source (`S11–S14`)** | Pre-triage & translation only; nurses retain clinical judgment; weekly 10% blind spot-checks prevent skill atrophy. |
| **S2 Success (`S21–S25`)** | `8.5 -> 2.5 min/alert` AHT, `1,020 h/mo` nurse capacity recovered, `10,325 EUR/mo` est. net savings. |
| **S3 Safety (`S31–S3A`)** | Named owner (`S31`), zero EHR writes without HITL (`S32`), fail-closed `S39` vitals/timestamp contract, `S37` log aligned with ISO/IEC 42001. |
| **S4 Steering (`S41–S42`)** | `human_in_the_loop` autonomy; clear split between Nurse (`45 EUR/h`) and Clinical Director (`110 EUR/h`). |
| **S5 Switch (`S51–S54`)** | `PAUSE` default state; `PT15M` HITL SLA -> `PT10M` Clinical Director escalation (`S53`); `ai_enabled=false` kill-switch (`S54`). |
| **S6 Sharpen (`S61–S68`)** | Weekly 50-case audit, `S34/S62` JSON/PII assertions, drift alert if nurse approval `< 82%` or latency `> 8s`. |

---

## How to Import / Configure

### 1. Run Python Fail-Closed Simulator & Tests (CI Verified)
```bash
python3 -m unittest discover -s tests -v
```
GitHub Actions CI (`.github/workflows/ci.yml`) runs all 20 unit tests (12 simulator tests + 8 n8n workflow structure tests) and JSON syntax checks on every push.

### 2. Import n8n Workflow (`workflows/patient_alert_triage.n8n.json`)
1. Open your `n8n` instance (`n8n Cloud` or self-hosted) -> **Workflows** -> **Import from File** -> select `workflows/patient_alert_triage.n8n.json`.
2. Configure **Header Auth** credentials on the `Patient Alert Webhook` node.
3. Set n8n Variables (`$vars.*` in n8n Cloud, or `$env.*` for self-hosted):
   - `AI_ENABLED` (`"true"` / `"false"` global operator kill-switch `S54`)
   - `VPC_LLM_TRIAGE_ENDPOINT`
   - `RPM_SENDER_EMAIL`
   - `TRIAGE_NURSE_EMAIL`
   - `EHR_AUDIT_ENDPOINT`
   - `CLINICAL_DIRECTOR_ESCALATION_ENDPOINT`
   - `MANUAL_QUEUE_ENDPOINT`
   - `S37_AUDIT_LOG_ENDPOINT`
   - `DEAD_LETTER_PAGERDUTY_ENDPOINT`

### 3. Blueprint Verification (`5 DR` + `9 CC`)
The `01`–`07` artifacts and BPMN 2.0 XML files are verified via `tools/validate_canvas.py` (`5 DR + 9 CC` checks, `0 errors`, also run in CI) and an internal AI Red-Team subagent audit ([08_red_team_review.md](docs/blueprint/08_red_team_review.md), `R1–R6`, `0 blockers`):
```bash
python3 tools/validate_canvas.py --canvas docs/blueprint/04_canvas_state.json
```

---

## Known Limitations

- **Structured-Pattern PII/PHI Masking (PoC Scope):** `src/triage_simulator.py` and the `n8n` Code node redact structured patterns (`email`, `MRN`, `11-digit/SSN`, `phone`, and `Patient: <Name>` prefixes with Unicode support). Addresses and unprefixed names are not masked in PoC, and pseudonymized payloads (`patient_pseudo_id`, vitals, `region_code`, `timestamp_utc`) remain personal health data under **GDPR Art. 9**. Production requires a regional clinical NER model (e.g., Presidio/spaCy in VPC).
- **Simulated External Endpoints & Hosting:** Demo workflow runs on `n8n Cloud` with synthetic payloads (no live PHI); EHR commit, VPC LLM inference, Clinical Director escalation, S37 audit store, and PagerDuty endpoints are parameterized via n8n Variables (`$vars.*` on `n8n Cloud`, or `$env.*` on self-hosted). Production requires self-hosted VPC `n8n` + Python FastAPI.
- **Secondary SLA & Critical Paging:** Clinical Director 10-min SLA (PT10M) is delegated to the escalation endpoint/PagerDuty; n8n does not re-escalate. In production, `CRITICAL` alerts should trigger parallel immediate paging (`< 2 min`) rather than waiting 15 min in an email queue. If PagerDuty itself is unreachable, the failure is visible only in n8n execution logs.
- **S37 Actor Identity:** `Build S37 Record` reads `responderEmail`/`userId` if returned by `n8n` `sendAndWait` (falling back to `'system'`), and always records `assigned_reviewer` (`$vars.TRIAGE_NURSE_EMAIL`).
- **EU MDR & EU AI Act Scope:** Clinical triage software in RPM is treated as **High-Risk** (EU MDR Regulation 2017/745 Class IIa+ alongside **ISO 14971**, **IEC 62304**, **ISO 13485**; under **Digital Omnibus Regulation (EU) 2026/1744** ([EUR-Lex 32026R1744](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R1744)), in force 27 July 2026, Annex I medical-device AI obligations apply from **2 August 2028**). HIPAA applies to US patient cohorts; GDPR applies to EU cohorts.

---

## Author & License

- **Author:** Dominik Rajczak ([GitHub](https://github.com/drajczak))
- **License:** MIT (see `LICENSE`)
- **Methodology Attribution:** *Adapted from Pascal Bornet's 3-tier & 6S model (The Human-Agent Orchestrator, 2026)* and *McKinsey QuantumBlack 5-Level ROI*.
