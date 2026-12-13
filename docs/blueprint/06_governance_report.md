# 06 — Governance Report: Multi-Region Patient Alert Triage & Clinical Escalation (RPM)

**Właściciel (Named Owner):** Dominik Rajczak (AI Implementation Lead) & On-Call Clinical Director  
**Branża:** HealthTech / Remote Patient Monitoring (RPM)  
**Etap wdrożenia:** `new design` | **Złożoność:** `hybrid team`  
**Ryzyko EU AI Act:** `high` | **Autonomia (S4):** `human_in_the_loop`

---

## 1. Streszczenie Wykonawcze (Executive Summary)
Platforma RPM obsługuje `12,000` alertów miesięcznie w ponad 70 krajach (30% z notatkami w językach lokalnych). Ręczne tłumaczenie, weryfikacja parametrów i routing zajmują średnio `8.5 min/alert` (`1,700 h/mies.`). Wdrożenie potoku **Safety-First** (strukturalne maskowanie PII/PHI + walidacja `S39` + triage LLM z deterministycznym progiem pilności + blokująca bramka HITL) skraca czas obsługi do `2.5 min/alert` (`-70%` na alertach AI, `-60%` łącznie), odzyskując `1,020 h/mies.` czasu pielęgniarek i generując szacowane `10,325 EUR/mies.` oszczędności netto (konserwatywnie przy `85%×88%`: `~898 h/mies.` i `~8,950 EUR/mies.`, zwrot `2.3–2.7 mies.`) przy CapEx `24,000 EUR`.

---

## 2. Podsumowanie Discovery i Audytu (12 Filarów)
- **EU MDR & EU AI Act:** Klasyfikacja **High-Risk** (oprogramowanie do triażu RPM jako wyrób medyczny EU MDR klasy IIa+ wraz z normami **ISO 14971**, **IEC 62304**, **ISO 13485**; na mocy rozporządzenia **Digital Omnibus (UE) 2026/1744** ([EUR-Lex 32026R1744](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R1744)) obowiązującego od 27 lipca 2026 r. termin dla systemów z Załącznika I przesunięto na **2 sierpnia 2028 r.**). Wymaga oceny wpływu, obowiązkowego HITL oraz rejestru decyzji `S37` zgodnego z zasadami rozliczalności **ISO/IEC 42001** (*aligned with*, nie jest to format pliku logów).
- **RODO/GDPR (pacjenci UE) & HIPAA (pacjenci USA):** PoC stosuje strukturalne maskowanie wzorców (`email`, `MRN`, `11-cyfrowe ID/SSN`, `telefon`, `Patient: <Imię>`); dane pseudonimizowane (`patient_pseudo_id`, parametry życiowe, `region_code`, `timestamp_utc`) pozostają danymi o zdrowiu w rozumieniu **art. 9 RODO** i wymagają regionalnego VPC.
- **Fail-Closed (`S39` / `S54`):** Brakujące lub `NaN` parametry życiowe oraz wyłącznik `ai_enabled = false` kierują sprawę bezpośrednio do kolejki ręcznej.

---

## 3. Architektura Procesu: AS-IS vs TO-BE (BPMN 2.0)
- **AS-IS (`02_process_as_is.bpmn`):** 3 wąskie gardła w torze pielęgniarki (`4.5m` tłumaczenie + `2.5m` EHR + `1.5m` routing) i ręczna eskalacja telefoniczna.
- **TO-BE (`03_process_to_be.bpmn`):** Rozdział na 4 niezależne tory: `Triage Nurse (HITL-1)`, `Clinical Director (Escalation S53)`, `AI Triage Agent` oraz `Systems & Guardrails`.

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

## 4. Tier 1 — Foundation: S1 Source (Mandat i Ludzki Fundament)
- **S11 Intencja:** Standaryzacja i wstępny triage alertów RPM z maskowaniem PII/PHI pod kontrolą człowieka; autonomiczne diagnozy i zapisy do EHR bez HITL są wyłączone z zakresu.
- **S12–S13 Rola ludzka:** Pielęgniarki zachowują wyłączną ocenę kliniczną i komunikację z pacjentem, uwalniając czas z ręcznego tłumaczenia.
- **S14 Ochrona przed zanikiem umiejętności:** Cotygodniowe ślepe przeglądy (10% próbki surowych parametrów przed wglądem w sugestię AI).

---

## 5. S2 Success (Mierzalne Rezultaty i Jakość)
- **S21–S24:** Ustrukturyzowany draft po angielsku z oceną pilności (`LOW|MEDIUM|HIGH|CRITICAL`) i zerowym wyciekiem pokrytych tokenów PII/PHI.
- **S25 Cel biznesowy netto:** Redukcja czasu obsługi z `8.5` do `2.5 min/alert` przy pokryciu `85%` (`1,020 h/mies.` odzyskanego czasu, `10,325 EUR/mies.` twardych oszczędności netto).

---

## 6. S3 Safety (Granice, Uprawnienia i Rozliczalność)
- **S31 Właściciel:** Dominik Rajczak (Technical) & On-Call Clinical Director (Clinical Safety).
- **S32–S36 Bramki:** Blokujący `Send-and-Wait` HITL przed zapisem do EHR; brak cichego odrzucania po timeoutcie SLA.
- **S38 Least Privilege:** Agent AI ma wyłącznie odczyt zmaskowanego payloadu; zapis do EHR wymaga tokenu po bramce HITL.
- **S39 Input Contract:** Wymaga `patient_pseudo_id`, `region_code`, niepustych numerycznych parametrów (`heart_rate_bpm`, `spo2_pct`, `systolic_bp_mmhg`) oraz `timestamp_utc` — każdy błąd zatrzymuje AI (*fail-closed*).
- **S3A Wycofanie:** Nadpisania `> 20%` przez 14 dni, incydent maskowania PII lub naruszenia SLA `> 5%`.

---

## 7. S4 Steering (Prawa Decyzyjne i Macierz Autonomii)
- **Poziom autonomii:** `human_in_the_loop` (Tier 1/4 — agent proponuje, człowiek zatwierdza).
- **S41–S42:** Pełna rozliczalność pomiędzy operatorem (`45 EUR/h`) a dyrektorem eskalacji (`110 EUR/h`).

---

## 8. S5 Switch (Wyjątki, Eskalacje i Manual Fallback)
- **S51–S52:** Domyślny stan `PAUSE` (fail-closed). SLA bramki HITL wynosi `15 min` (`PT15M`).
- **S53 Wtórna eskalacja:** Po przekroczeniu `PT15M` zdarzenie `Boundary_SLA_15m` kieruje sprawę do `Lane_Clinical_Director` (`PT10M` SLA), nigdy jako odrzucenie.
- **S54 Manual Fallback:** Flaga `ai_enabled = false` omija warstwę AI i kieruje ruch wprost do kolejki ręcznej.

---

## 9. S6 Sharpen (Kontrola Dryfu i Human Layer Index)
- **S61–S68:** Cotygodniowy spot-check 50 spraw, automatyczne asercje JSON/PII przed HITL, przegląd 100% spraw `CRITICAL` oraz pętla *„Solve for N, Not for 1”* dla nadpisań. Próg alarmowy dryfu: spadek akceptacji poniżej `82%` lub latencja `> 8 s` w oknie 24h.

---

## 10. Wyniki Checkpointów: DR (5) & CC (9)
- Walidacja wykonywana automatycznie przez `validate_canvas.py` (Faza 3) oraz izolowanego subagenta Red-Team (Faza 3.5) przed przejściem do Tier 3.

---

## 11. Model ROI (McKinsey 5 Poziomów) i Budżet (CapEx / OpEx)
- **CapEx (Etapy 1–2: Discovery i Pilot):** `240 h` × `100 EUR/h` = `24,000 EUR`.
- **OpEx:** `1,150 EUR/mies.` (VPC LLM + self-hosted n8n + monitoring).
- **Capacity Recovered:** `1,020 h/mies.` (stawka operatora `45 EUR/h`).
- **Hard Cash Net Savings:** `10,325 EUR/mies.` (25% konwersji na uniknięte nadgodziny = `11,475 EUR` − `1,150 EUR` OpEx) → **Payback: `~2.3 miesiąca`**.

---

## 12. Most do Tier 3 (Configuration) — Wytyczne dla SDD
- Implementacja Tier 3 (`workflows/patient_alert_triage.n8n.json` + `src/triage_simulator.py`) może ruszyć wyłącznie po uzyskaniu `OVERALL: PASS` z `validate_canvas.py` i `VERDICT: PASS` z audytu Fazy 3.5 (**Last Human Decision**).
