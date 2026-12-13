# 01 — AI Discovery & Pre-Deployment Audit: Multi-Region Patient Alert Triage (RPM)

**Workflow Name:** Multi-Region Patient Alert Triage & Clinical Escalation (RPM)  
**Named Owner (S31):** Dominik Rajczak (Forward Deployment Strategist — AI Implementation Lead) & On-Call Clinical Director (Clinical Safety Co-Owner)  
**Industry:** HealthTech / Remote Patient Monitoring (RPM)  
**Deployment Stage:** `new design` | **Complexity:** `hybrid team`  
**Mode:** `safety-first` (mandatory for EU AI Act High-Risk)

> **Definitions:** `HITL` = Human-in-the-Loop, `SDD` = Spec-Driven Development, `DR/CC` = Deployment Readiness / Cross-Layer Consistency, `RPM` = Remote Patient Monitoring, `PHI` = Protected Health Information, `PII` = Personally Identifiable Information, `EHR` = Electronic Health Record.

---

## 1. Executive Summary & Context (Digis / Fiverr Enterprise Alignment)

Global RPM platforms operating across 70+ countries face severe operational friction in clinical triage: wearable sensors and patient apps generate high volumes of multilingual alerts that require fast validation, translation, and EHR documentation. This blueprint applies the **AI Implementation Blueprint** protocol (*adapted from Pascal Bornet's 3-tier & 6S model*, 2026) to design a **fail-closed, HITL-governed** triage pipeline before writing production code.

---

## 2. 12 Pillars of AI Discovery (Stage 1)

| # | Pillar | Findings & Architectural Decision |
|---|---|---|
| 1 | **Business Problem & Bottlenecks** | 3 bottlenecks in AS-IS triage: (1) manual translation of non-English patient notes (`4.5 min/alert`), (2) manual vitals cross-check (`2.5 min/alert`), (3) manual escalation routing (`1.5 min/alert`). Total: `8.5 min/alert`. |
| 2 | **Measurable KPIs** | Reduce nurse handling time from `8.5 min/alert` to `2.5 min/alert` (including HITL review). Enforce `15 min` primary SLA (`PT15M`) and `10 min` secondary escalation SLA (`PT10M`, enforced by the escalation endpoint / PagerDuty). |
| 3 | **Data State & APIs** | Sensor payloads arrive as JSON webhooks (`patient_pseudo_id`, `region_code`, `timestamp_utc` ISO 8601, `vitals`: `heart_rate_bpm` `20–250`, `spo2_pct` `40–100`, `systolic_bp_mmhg` `50–260`, `note`). Missing, `NaN`, invalid ISO timestamps, or out-of-range vitals trigger fail-closed `S39` rejection to manual queue. |
| 4 | **Volumes & Variability** | `12,000 alerts/month` (~400/day across 70+ countries; 30% non-English notes; 15% expected sensor/data anomalies routed to manual fallback). |
| 5 | **Error Tolerance & Cost of Mistake** | **Zero tolerance** for silent drops or autonomous clinical decisions. A missed critical alert carries severe patient safety, legal, and reputational risk. |
| 6 | **Human-in-the-Loop (HITL)** | **Mandatory blocking HITL (`userTask`)** before any EHR write or care-team dispatch. Timeout (`PT15M`) escalates to On-Call Clinical Director (`S53`), never silent rejection. |
| 7 | **Integrations & Protocols** | Webhook ingestion → Structured PII/PHI Masker (Python simulator in PoC / JS Code node in `n8n`) → VPC LLM Triage + Deterministic Severity Floor → `n8n` `Send-and-Wait` HITL → EHR REST API / S37 Audit Log / Dead-Letter PagerDuty. |
| 8 | **Legal & Regulatory (EU AI Act, MDR, HIPAA, GDPR)** | **EU MDR & EU AI Act: High-Risk** (clinical triage software falls under EU MDR Regulation 2017/745 Class IIa+ alongside **ISO 14971**, **IEC 62304**, and **ISO 13485**; under **Digital Omnibus Regulation (EU) 2026/1744** ([EUR-Lex 32026R1744](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R1744)), in force 27 July 2026, Annex I medical-device AI obligations apply from **2 August 2028**). **GDPR/RODO (EU cohorts) & HIPAA (US cohorts):** PoC uses structured-pattern masking (`email`, `MRN`, `11-digit/SSN`, `phone`, `Patient: <Name>`); addresses and unprefixed names are not masked in PoC, and pseudonymized payloads (`patient_pseudo_id`, vitals, `region_code`, `timestamp_utc`) remain personal health data under **GDPR Art. 9**. Decision log `S37` is **aligned with ISO/IEC 42001 accountability principles** (not a log file format). |
| 9 | **Organizational Readiness** | Triage nurses retain final clinical judgment; AI removes repetitive translation and formatting while preserving clinical pattern-recognition skills (`S14`). |
| 10 | **Architecture & Data Residency** | Demo runs on `n8n Cloud` (PoC with synthetic payloads, no live PHI); production requires regional VPC deployment (EU / US data residency), zero third-party LLM training retention, and self-hosted `n8n` + Python FastAPI microservice. |
| 11 | **Fail-Safe & Kill-Switch (`S54`)** | Global operator env flag (`AI_ENABLED = false`) + `S39` fail-closed contract validation route all traffic directly to the Manual Triage Queue (`PAUSE` state). |
| 12 | **Ownership Model** | Business & Technical Owner: Dominik Rajczak; Clinical Safety & Escalation Owner: On-Call Clinical Director. |

---

## 3. Feasibility & Impact Matrix

- **Quadrant:** `strategic_bet` (High Business Impact, Medium Technical/Regulatory Feasibility due to High-Risk EU AI Act & HIPAA compliance gates).
- **Decision:** Proceed only under `safety-first` 6S governance with blocking HITL and 100% deterministic `S39` input validation.

---

## 4. 5-Level ROI Model (Source: McKinsey QuantumBlack) & Budget

> **ROI Hygiene Rule:** **Capacity recovered (`h/month`)** is strictly separated from **Hard Cash Savings (`EUR/month`)**.

### Hourly Rates
- **Triage Nurse (Operator):** `45 EUR/h`
- **On-Call Clinical Director (Escalation Owner):** `110 EUR/h`

### CapEx & OpEx
- **CapEx (Stages 1–2 Discovery, Pilot & Governance):** `240 h` total (`60 h` Discovery & EU AI Act/HIPAA Scoping + `90 h` Integrations, PII Masking & n8n/Python Build + `50 h` Edge-Case & Fail-Closed Testing + `40 h` Governance, BPMN & Docs) × `100 EUR/h` blended rate = **`24,000 EUR`**. *(Stages 3–4 multi-region rollout, clinical NER, and parallel MDR Notified Body certification are scoped separately.)*
- **OpEx (Monthly):** **`1,150 EUR/month`** (VPC LLM inference, self-hosted n8n infrastructure, drift & log monitoring).

### 5-Level ROI Breakdown
1. **Level 1 — Financial Impact (FP&A):**
   - **Capacity Recovered:** `12,000 alerts/month` × `85%` valid AI-draft coverage = `10,200 alerts/month` × `6.0 min` saved (`8.5 min` → `2.5 min`) = **`1,020 h/month`** of Triage Nurse capacity (not direct cash).
   - **Estimated Net Savings (Capacity → 25% Overtime/Agency Conversion):** `10,325 EUR/month` (`255 h/month × 45 EUR/h = 11,475 EUR/month` gross minus `1,150 EUR/month` OpEx) → **Payback: `~2.3 months`** (total nursing hours across all 12,000 alerts drop from `1,700 h` to `~680 h`, `-60%` overall; `-70%` on AI-handled alerts).
   - **Conservative Sensitivity (`85%` valid × `88%` nurse acceptance = `74.8%`):** `~898 h/month` capacity recovered, **`~8,950 EUR/month`** estimated net savings, **`~2.7 months`** payback. *(Director escalation governance at `110 EUR/h` for `< 2%` SLA timeouts is budgeted separately under clinical oversight.)*
2. **Level 2 — Strategic Outcomes:** Faster time-to-triage across 70+ countries; reduced clinician burnout and SLA breaches.
3. **Level 3 — Operational KPIs:** Handling time `8.5 min` → `2.5 min`; SLA breach escalation rate `< 2%`.
4. **Level 4 — User Adoption:** `85%` valid alert coverage (`15%` routed to manual fallback due to `S39` sensor/data gaps); target nurse approval without major rewrite `>= 88%`.
5. **Level 5 — Technical Performance:** PII/PHI leak rate `0%` on masked fields; `S39` schema validation latency `< 50 ms`; end-to-end pre-triage latency `< 4 s`.
