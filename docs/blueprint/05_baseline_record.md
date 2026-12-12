# 05 — Baseline Record: Multi-Region Patient Alert Triage (RPM)

**Workflow Name:** Multi-Region Patient Alert Triage & Clinical Escalation (RPM)  
**Baseline Date:** 2026-12-12  
**Owner (S31):** Dominik Rajczak & On-Call Clinical Director  
**Scope:** AS-IS vs. TO-BE Baseline for 12,000 alerts/month across 70+ countries

---

## 1. AS-IS Baseline Metrics (Before AI Implementation)

| Metric | Baseline Value (AS-IS) | Source / Notes |
|---|---|---|
| Monthly Alert Volume | `12,000 alerts/month` | ~400/day across multi-region RPM clinics |
| Non-English Free-Text Notes | `30%` (`3,600 alerts/month`) | Requires manual translation before EHR logging |
| Average Handling Time (AHT) | `8.5 min/alert` | Translation `4.5m` + EHR check `2.5m` + Routing `1.5m` |
| Monthly Nursing Hours Spent | `1,700 h/month` | `12,000 × 8.5 / 60` |
| Triage Nurse Hourly Rate | `45 EUR/h` | Standard clinical operator rate |
| Clinical Director Hourly Rate | `110 EUR/h` | Secondary escalation owner rate |

---

## 2. TO-BE Target Metrics & Guardrails

| Metric | Target Value (TO-BE) | Verification Method |
|---|---|---|
| Valid AI-Draft Coverage | `85%` (`10,200 alerts/month`) | `15%` routed to manual fallback via `S39` fail-closed gate |
| Target Handling Time (with HITL) | `2.5 min/alert` | Measured at `Task_HITL_Approve` (`Send-and-Wait` timestamp delta) |
| Capacity Recovered (Nurse) | `1,020 h/month` | `10,200 × 6.0 min saved / 60` (Capacity ≠ Hard Cash) |
| Estimated Net Savings (25% Conv.) | `10,325 EUR/month` | `25%` overtime/agency conversion (`11,475 EUR`) − `1,150 EUR` OpEx (`~8,950 EUR` at `85%×88%`) |
| Implementation CapEx (Stages 1–2) | `24,000 EUR` (`240 h`) | Discovery `60h` + Pilot Build `90h` + Edge/Test `50h` + Governance `40h` |
| Payback Period (Base / Conservative) | `2.3 / 2.7 months` | `24,000 EUR / 10,325 EUR/month` (base) or `~8,950 EUR/month` (`85%×88%`) |
| Primary HITL SLA (`S51`) | `15 min` (`PT15M`) | Enforced by BPMN `Boundary_SLA_15m` timer |
| Secondary Escalation SLA (`S53`) | `10 min` (`PT10M`) | Escalated to `Lane_Clinical_Director` |
| Nurse Override Rate Limit (`S3A`) | `< 12%` target (`> 20%` rebuild) | Tracked in `S37` decision log |
