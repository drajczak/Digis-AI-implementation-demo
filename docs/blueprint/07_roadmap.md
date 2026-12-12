# 07 — Implementation Roadmap & Prioritized Backlog: Multi-Region Patient Alert Triage (RPM)

**Workflow Name:** Multi-Region Patient Alert Triage & Clinical Escalation (RPM)  
**Owner:** Dominik Rajczak (Forward Deployment Strategist)  
**Scope:** Customizing an existing enterprise RPM platform by integrating with the client's alert stream and EHR (via **HL7 FHIR** in production) without replacing core clinical systems.

---

## 1. Phased Delivery Roadmap (14 Weeks)

| Phase | Timeline | Objective | Exit Gate |
|---|---|---|---|
| **Phase 0: Discovery & Compliance** | Weeks 1–2 | Stakeholder workshops, 12-Pillar Discovery, EU MDR / EU AI Act (Aug 2028) & GDPR Art. 9 / HIPAA scoping, HL7 FHIR / EHR API mapping | Signed `01_discovery_and_audit.md`, `04_canvas_state.json`, and `validate_canvas.py` PASS |
| **Phase 1: 1-Region Pilot (Shadow Mode)** | Weeks 3–6 | Deploy in 1 EU region in **shadow mode** (AI drafts logged to `S37` without writing to EHR); validate `S39` contract, `S54` kill-switch, and nurse acceptance (`>= 88%`) | `0` unmasked covered PII leaks; `>= 88%` nurse agreement on blind sample |
| **Phase 2: Multi-Region Rollout** | Weeks 7–10 | Enable blocking HITL (`PT15M` SLA) + EHR write (HL7 FHIR) across EU/US cohorts; onboard regional VPC endpoints and multilingual prompt evals | SLA escalation rate `< 2%`; AHT `<= 2.5 min` on AI-handled alerts |
| **Phase 3: Clinical NER & `CRITICAL` Paging** | Weeks 11–14 | Replace regex masker with VPC clinical NER (Presidio/spaCy) for free-text names/addresses; add parallel `< 2 min` paging for `CRITICAL` alerts | Full NER recall benchmark PASS; `< 2 min` critical alert delivery verified |

---

## 2. Prioritized Task Backlog (MoSCoW — 10 Tasks)

| ID | Phase | Task | Priority | Acceptance Criteria |
|---|---|---|---|---|
| **T-01** | Phase 0 | Map client alert webhook & HL7 FHIR EHR payload schema | **Must** | Field-level mapping for `patient_pseudo_id`, `region_code`, `timestamp_utc`, and 3 vitals signed off by client EHR lead |
| **T-02** | Phase 0 | Complete EU MDR Class IIa+ / EU AI Act & DPIA / BAA sign-off | **Must** | Legal/Clinical Safety approval of GDPR Art. 9 (EU) & HIPAA (US) data-residency boundaries |
| **T-03** | Phase 1 | Deploy `S54` global kill-switch (`$vars.AI_ENABLED`) & `S39` fail-closed gate | **Must** | `AI_ENABLED="false"` or missing/`NaN` vital routes 100% of test payloads to Manual Queue with `fallback_reason` |
| **T-04** | Phase 1 | Configure regional VPC LLM endpoint & deterministic severity floor (`S34/S62`) | **Must** | LLM cannot downgrade below vital-sign floor (`SpO2 < 90` always `CRITICAL`); `floor_applied` logged in `S37` |
| **T-05** | Phase 1 | Run 4-week Shadow Mode evaluation on 1 pilot region | **Must** | Nurse override rate `< 12%` (`88%+` agreement); `0` silent drops in `S37` audit log |
| **T-06** | Phase 2 | Enable blocking HITL (`Approve`/`Decline`, `PT15M`) & `S53` escalation | **Must** | `Approve` writes `summary_en` to EHR; `Decline` routes to Manual Queue; `15m` timeout escalates to Clinical Director |
| **T-07** | Phase 2 | Connect live `S37` immutable audit store & PagerDuty dead-letter | **Should** | Every terminal path (`EHR_COMMITTED`, `MANUAL_FALLBACK`, `CLINICAL_DIRECTOR_ESCALATION_S53`) has a matching `S37` row |
| **T-08** | Phase 2 | Roll out multilingual note translation across top 10 clinic languages | **Should** | Bilingual clinical spot-check score `>= 95%` accuracy on non-English free-text notes |
| **T-09** | Phase 3 | Replace structured regex masker with VPC clinical NER (Presidio/spaCy) | **Should** | Unprefixed names and street addresses redacted before LLM inference (`>= 98%` recall on test corpus) |
| **T-10** | Phase 3 | Add parallel `< 2 min` paging for `CRITICAL` alerts bypassing `15m` inbox wait | **Could** | `CRITICAL` alerts trigger immediate PagerDuty/SMS alongside nurse HITL queue |
