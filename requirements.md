# PointVaccin – Requirements

Case: GSK × START Hack League Zürich 2026. Sources: case description (`Description.html`), data pack (`README.pdf`, `Data/`).

## 0. Context and scope

- **Legal regime:** the app is used from **1 January 2027** and always applies the rules in force from that date (KLV Art. 12a reference document, version 01.01.2027). Pre-2027 rules are never applied.
- **Reference date ("today")** is used to work out what is due and to calculate the next dose date. It defaults to the current date and can be changed for demos and tests. The data pack booklets assume 05.12.2026. Changing the reference date never changes which legal rules apply (always 2027).
- **Target users:** trained pharmacists at the counter. Patients are aged 16 or older.
- **Data:** only the frozen data pack (as of 02.12.2026). Nothing is added and nothing is stored.

### Vaccines in scope (status and calculation mandatory)
We follow the **data pack**, which lists 8 vaccines ([README.pdf](README.pdf) §1, "The 8 vaccines your solution must cover"; confirmed by `Data/Cantonal_table.xlsx` and `Data/Sources_metadata.xlsx` row T01). The case description (`Description.html`) names only the first 6 and says the final list is confirmed at the kick-off.

1. Influenza
2. COVID-19
3. Tick-borne encephalitis (FSME/TBE)
4. Herpes zoster (shingles)
5. Diphtheria-tetanus booster (± pertussis, ± polio). Every combination in a booklet (dT, dTpa, dTpa-IPV…) counts toward the diphtheria-tetanus status. Cantons differ on which combinations pharmacies may give (e.g. FR: no polio combination).
6. Pneumococcal
7. Meningococcal
8. RSV

All 8 vaccines are built and tested together. Vaccines are data rows in the rules engine, not separate code.

Other vaccines found in booklets (MMR, hepatitis, HPV, travel…) are a bonus: read them and list them, with no status required.

### Three mandatory parts
1. **Counter assistant** (core)
2. **Part A – Patient explainer**
3. **Part B – Booklet reader**

---

## 1. Counter assistant

### 1.1 Inputs entered by the pharmacist
| Field | Notes |
|---|---|
| Date of birth | Preferred over age, so boundaries are exact (e.g. turning 65 next month). If the patient is under 16, answer at once: "outside pharmacy scope, doctor needed". |
| Canton | Canton of the pharmacy (26 cantons). |
| Vaccination history | From the booklet reader (Part B), checked and corrected by the pharmacist. The pharmacist can also enter it by hand. "No booklet available" must be an option, because unknown status without a record means a medical order is needed. |
| Health information | See 1.2 and 1.3. Every question offers yes / no / unknown. |
| Requested vaccination(s) | Optional. If empty, evaluate all 8 vaccines. If filled in, show the requested ones first and still list the others that are due. |
| Language | Language of the pharmacist interface: DE, FR, EN, IT. |

### 1.2 Health information
Each question is tagged with the decision it affects.

**A. Gates that make the pharmacy not allowed / doctor needed** (from the KLV 2027 rules and the cantonal general conditions):
- Pregnancy
- Immunodeficiency or immunosuppressive therapy
- Autoimmune disease (excluded in AR, SG and ZH)
- Known contraindication or a severe reaction to a previous vaccination
- Post-exposure situation (e.g. an injury). Exception: tetanus prophylaxis after an injury, when basic immunisation is complete.
- Basic immunisation against diphtheria, tetanus or polio is incomplete (catch-up needs a medical order)
- Live vaccine involved (not given in pharmacies; relevant only for bonus vaccines)

**B. Postpone (not today, no referral):**
- Fever or acute illness today

**C. Recommendation drivers** (decide whether a vaccine is *recommended*, per the Swiss vaccination plan 2026, D01):
- Chronic diseases and other risk-group conditions, as listed in D01 for influenza, COVID-19, pneumococcal, shingles, RSV and meningococcal. Extract the exact list from D01; do not invent it.
- Residence or travel in TBE risk areas
- Occupational or other exposure (e.g. healthcare worker, close contact with infants for pertussis), as defined in D01

Gates and the postpone question go on the fixed first form. Recommendation drivers are asked only as follow-ups (see 1.3).

### 1.3 Question flow: fixed first form, then follow-ups

**Fixed first form** (the same for every patient, always shown):

| # | Question | Purpose |
|---|---|---|
| 1 | Booklet: upload/photograph, or "no booklet available" | Vaccination history (Part B) |
| 2 | Date of birth | Age-based rules; under 16 → doctor needed at once |
| 3 | Canton (defaults to the pharmacy's canton) | Cantonal permission |
| 4 | Requested vaccine(s) (optional; empty = check all 8) | Ordering of the result |
| 5 | Pregnant? | Gate |
| 6 | Immunodeficiency or immunosuppressive therapy? | Gate |
| 7 | Autoimmune disease? | Gate |
| 8 | Severe reaction to a previous vaccination, or known contraindication? | Gate |
| 9 | Here because of an injury or exposure (e.g. wound needing tetanus cover)? | Gate (post-exposure) |
| 10 | Fever or acute illness today? | Postpone |

The booklet is asked first so the photos can be taken and read while the rest is answered (decided by Giulio, 05.12.2026). Questions 5–10 are answered yes / no / unknown. The gates are on the first form because they apply to almost every vaccine and can make the rest of the questions unnecessary.

**Follow-up round** (only questions that can still change an answer):

| Follow-up question | Used by | Skipped when |
|---|---|---|
| Chronic illness or other risk condition? One checklist with the D01 categories, asked once for all vaccines | Influenza, COVID-19, pneumococcal, shingles, RSV, meningococcal | Age alone already decides the vaccine, or a doctor is needed anyway |
| Lives in canton Ticino? If yes: stays at times elsewhere in Switzerland? (all of Switzerland except TI is a TBE risk area, see 5.2) | TBE | Booklet shows TBE up to date |
| COVID-19 vaccination or confirmed infection in the last 6 months? | COVID-19 | Not in a COVID-19 target group, or the booklet already shows a dose in the last 6 months |
| Exposure through work or household (healthcare, close contact with infants or people at risk) | Influenza, pertussis | Already recommended for another reason |
| Was basic immunisation completed? | Diphtheria-tetanus | Booklet shows it clearly |
| Confirm an uncertain booklet entry (e.g. "2004 or 2007?") | Any vaccine | The entry does not change the status or next dose date |

**Engine logic:**
- The backend is a **deterministic rules engine**. For each vaccine, the rules declare which facts they need (age, canton, dose history, health facts).
- After the first submission, the engine finds the facts that are still unknown and **would change the answer**. The frontend asks only those, all on one screen, in the order of the follow-up table above.
- Aim for **at most one follow-up round**, so the 30-second target holds.
- If the pharmacist answers "unknown" to a fact that decides the answer, the result for that vaccine is "I don't know", with where to check, or "doctor needed" when the rules say so.

### 1.4 Decision pipeline (per vaccine)
1. **Recommendation** (Swiss vaccination plan, D01): is the vaccine recommended for this person (age, risk group, exposure)?
2. **Status** from the vaccination history and the reference date: up to date / booster due / catch-up needed / information missing / postpone.
3. **Next dose date**, calculated from the coded intervals in D01.
4. **Cantonal permission** (cantonal table, sheets Rules and Cantons): allowed / follow-up doses only (first dose needs a doctor) / not in cantonal list. Apply the vaccine-specific minimum age (e.g. NE shingles: over 65) and the canton's general conditions (pregnancy, immunodeficiency, autoimmune disease, etc.).
5. **Insurance (OKP, 2027)** (KLV Art. 12a reference document D02, BAG commentary D03, sheet National_2027): covered without a medical order / medical order needed for coverage / not reimbursed (e.g. RSV for non-pregnant adults, per D05).
6. **Final verdict:** "can be given in this pharmacy" or "a doctor is needed for this case", with the reason.

### 1.5 The recommendation (output per vaccine)
| Field | Values |
|---|---|
| Vaccine | Generic name only, no brand |
| Status | Up to date · Booster due · Catch-up needed · Information missing · Postpone · Not recommended |
| Next dose date | Plain text date or "now", with a separate "More information" button when a calculation or reason is available (see 4.3). |
| Pharmacy permission | Allowed here · Follow-up doses only · Doctor needed |
| Insurance (OKP) | Covered · Medical order needed · Not reimbursed · Unknown |
| Why | 1–2 plain sentences |
| Sources | See 4.1 |
| Warnings | E.g. cantonal source is old or pharmaSuisse-only, sources conflict, a booklet entry is uncertain |

Layout: one row per vaccine, readable at a glance (due or not → which vaccine → allowed here or doctor → why).

**Pharmacist briefing** (team addition, Marek, 06.12.2026): a pharmacy assistant can run the whole visit (booklet, questions) and print **a short briefing (one or two sheets) for the pharmacist** who takes the client over right after, with an optional handover note the assistant types in before printing. It shows first what still needs the pharmacist (safety answers yes or unknown, open results, unsure booklet entries, entries the assistant confirmed), then the decision for each vaccine with its reason, every question in short form with its answer choices and the one chosen, and the booklet as read. It looks like the app's screens (Marek, 06.12.2026). In the screen language, printed by the browser, never stored; no QR code to reopen the case, and the questions are not asked again because the handover is immediate.

---

## 2. Part A – Patient explainer
- After the decision, generate a **short, neutral, plain-language** explanation: which vaccines are due, which can be given today, and which need a doctor and why.
- **Language chosen separately** from the pharmacist interface (the patient's language may differ): DE, FR, EN, IT.
- Show it on screen, plus a **PDF with a print option**. The PDF is generated on the fly and never stored.
- No brand names, no promotion, no diagnosis. Include no personal data beyond what the pharmacist chooses to add.
- List estimated future doses in the patient explanation and explain that the dates assume earlier doses are given as planned.

---

## 3. Part B – Booklet reader
- The pharmacist **photographs or uploads** the booklet pages (multiple double-page photos per booklet).
- The tool extracts every entry: vaccine, date, and dose number if present. It handles handwriting, French and German entries, and **brand names**, which a coded brand → vaccine table maps to the generic vaccine.
- Entries that can't be read with certainty are **marked as uncertain**, never guessed.
- The result is shown as an **editable list** for the pharmacist to check and correct. The confirmed list becomes the vaccination history for the counter assistant.
- Status per vaccine: up to date / booster due / catch-up needed / information missing (computed by the rules engine, not by the image-reading model). It is shown with the results, after the follow-up questions; the booklet review shows only what was read, with each dose's number in its series (Marek, 05.12.2026).

---

## 4. Must-have requirements

### 4.1 Sources for every answer
Every coded rule carries a citation: document ID (from `Sources_metadata.xlsx`), page or section, the **exact passage**, the document version and date. The answer shows the citations for every rule that fired.

### 4.2 "I don't know"
If the data doesn't answer the question, say so explicitly and tell the pharmacist where to check (document and section, cantonal office, or doctor). A wrong answer is worse than no answer.

### 4.3 Show calculation
At least two vaccines (planned: **dT(pa) booster** and **TBE booster**; **shingles** if time allows) show a calculation under "More information". It shows the last dose date, the interval rule applied and its source, and the resulting next dose date.

### 4.4 Explicit rules
Age limits, intervals, cantonal permissions and insurance rules are coded as explicit, traceable rules (data tables + rules engine), not left to a language model. Plain RAG over the PDFs is not enough. A language model may only be used to:
- read booklet images (output is always checked by the pharmacist),
- phrase explanations and translations from structured results (it never changes a decision).

### 4.5 Conflicting or outdated information
- Order of precedence: **official document > cantonal table**, and **cantonal text > pharmaSuisse overview**.
- Cantonal permission and OKP coverage are separate questions. Pre-2027 cantonal statements about reimbursement (e.g. GE: "prescription needed if reimbursed"; TI: "vaccine and act paid by patient") are shown as a **warning**. Coverage is decided by the KLV 2027 rules. *Confirm with GSK mentors.*
- Rows marked "pharmaSuisse only" or "older cantonal text" show a warning that the rule may have changed.
- When sources genuinely conflict and precedence doesn't resolve it → "I don't know" + where to check.

### 4.6 Speed
Target 30 seconds from submission to answer, never more than 1 minute, booklet reading included.

### 4.7 Languages
The same decision in German and French (the decision is language-independent, so only the wording is translated). English and Italian are a bonus.

### 4.8 Neutrality
No brand recommendations, no promotion. The tool informs, the pharmacist decides.

### 4.9 No diagnosis
No diagnosis, and no medical referral decision beyond "a doctor is needed for this case".

### 4.10 Privacy
Work only with the fictional data provided. Nothing is stored: no database of patients, no logs with personal data, and PDFs are generated on the fly.

---

## 5. Vaccine rules (logic table)

Rules for patients aged 16 or older, extracted from the official documents. Each rule becomes a coded row in the rules engine, with its citation (4.1). Page numbers are the PDF pages.

- **D01** Swiss vaccination plan 2026 (Stand Februar 2026)
- **D02** KLV Art. 12a reference document, version 01.01.2027
- **D03** BAG commentary on the KLV changes (AS 2026 336)
- **D05** BAG Bulletin RSV, update 2026 (published 29.09.2026)

### 5.1 Rules that apply to every vaccine
| Rule | Logic | Source |
|---|---|---|
| Age boundaries | "ab 65 Jahren" = from the 65th birthday; "Alter 16–24" = from the 16th birthday to the day before the 25th | D02 p.3 |
| Minimum age for pharmacy + OKP | Under 16 → doctor needed | D03 p.3; National_2027 |
| Medical order needed for OKP | Immunodeficiency; unknown vaccination status without a record; pregnancy; live vaccines; post-exposure vaccination (except tetanus prophylaxis after injury with complete basic immunisation); catch-up of basic immunisation against diphtheria, tetanus, polio; mpox → **doctor needed** | D03 p.3–4; National_2027 |
| Occupational and travel indications | Never covered by OKP → "recommended, not reimbursed" | D02 p.2 |
| Franchise | Vaccinations under Art. 12a KLV are exempt from the franchise; the co-payment (Selbstbehalt) still applies | D02 p.2 |
| Cantonal permission | Look up canton × vaccine in `Cantonal_table.xlsx` (Rules + Cantons). Apply min. age, "follow-up doses only" and general conditions | Cantonal table |

### 5.2 Per-vaccine rules
| Vaccine | Recommended for (≥16) | Schedule → next dose rule | OKP 2027 (D02) | Doctor needed / special cases |
|---|---|---|---|---|
| **Influenza** | All ≥65; pregnant or ≤4 weeks postpartum; chronic diseases listed in D01; nursing-home residents; regular contact with risk persons or infants <6 months; healthcare and childcare staff; contact with poultry/wild birds (D01 p.15 §1.5c, p.25 §3.1e) | 1 dose every season, ideally mid-October to start of the flu wave. **Due** if no dose this season → next: next season | Covered: ≥65 and the risk conditions in §4.6 (p.6–8). Not covered: contacts and occupational indications | Pregnancy → doctor. Immunosuppression → doctor |
| **COVID-19** | All ≥65; ≥16 with conditions listed in D01, incl. trisomy 21; pregnant (2nd/3rd trimester) (D01 p.16 §1.5e, p.29 §3.1k) | 1 dose in autumn/winter (ideally mid-Oct–Dec), **at least 6 months** after the last dose or confirmed infection → next = max(last dose or infection + 6 months, season start) (D01 p.30) | Covered: ≥65; ≥16 with the conditions in §4.16 (p.17–18) | Pregnancy, severe immunosuppression, transplant → doctor |
| **TBE** | Everyone who lives in or stays at times in a risk area = **all of Switzerland except canton Ticino** (D01 p.22 §3.1a; D02 p.14) | Primary: 3 doses at 0, 1 and 6–12 months (2nd → 3rd interval per product). Booster **every 10 years** → next = last dose + 10 years (D01 p.22) | Covered (§4.11 p.14); not for occupational indication | Immunodeficiency → doctor (possible 4th dose) |
| **Herpes zoster** | Immunocompetent ≥65; ≥50 with current or future immunodeficiency; ≥18 with severe immunodeficiency (D01 p.15 §1.5b, p.24 §3.1d). Regardless of past varicella or zoster, or of a previous live zoster vaccine | 2 doses at 0 and **2 months** → dose 2 = dose 1 + 2 months. At least 2 months after a previous live zoster vaccine (D01 p.15) | Covered: ≥65 and the risk groups in §4.17 (p.19); adjuvanted subunit vaccine only | Risk indications all involve immunodeficiency → doctor. Active zoster episode → postpone (D01 p.24) |
| **Diphtheria-tetanus (± pertussis, ± polio)** | With complete basic immunisation: booster at 25 (with pertussis, dTpa), 45, 65, then every 10 years. dTpa also for anyone with regular contact with infants <6 months, if no pertussis vaccination in the last 10 years (D01 p.14 §1.4a, p.15 §1.5a, p.26 §3.1g) | **Interval depends on age at the last dose:** given at 16–24 → +10 years; at 25–64 → +20 years; at ≥65 → +10 years (D01 p.14–15; D02 p.4). Min. interval dTpa after last tetanus: 2 years at 25 (D01 p.14); 4 weeks for infant contacts (D01 p.26) | Covered: boosters per §4.1 (p.4). Pertussis: not covered to protect others (family, job) (§4.2 p.5) | Incomplete or unknown basic immunisation (<3 doses) → catch-up → doctor. Injury → see Table 10 (D01 p.42); tetanus prophylaxis possible in pharmacy if basic immunisation complete (D03 p.4), **but D02 p.4 says "nach ärztlicher Anordnung"** → open question. Pregnancy → doctor |
| **Pneumococcal** | All ≥65, once, with a conjugate vaccine (PCV); ≥18 with risk conditions listed in D01 (D01 p.15–16 §1.5d, p.26–27 §3.1h) | ≥65: no PCV yet → 1 dose. Only PCV13 or PCV15 → 1 higher-valent dose if ≥1 year since. Already a higher-valent PCV at ≥65 → **up to date**. Only PPV23 → 1 PCV dose if ≥12 months since (D01 p.16) | Covered: ≥65 once; extra dose for ≥65 vaccinated with PCV13/15 between 01.01.2023 and 31.12.2025; risk persons only from 18 (§4.8 p.10–11) | Most risk conditions involve immunosuppression or transplant → doctor. Booklet brand → valency mapping needed (PCV13/15/20/21, PPV23) |
| **Meningococcal (ACWY, B)** | Age 16–19: catch-up ACWY 1 dose, MenB 2 doses (D02 §4.9–4.10 p.12–13). Risk groups (complement deficiency, asplenia, etc.); exposure: recruits, labs, travel (D01 p.25–26 §3.1f) | ACWY: 2 doses ≥1–2 months apart for risk groups; MenB: 2 doses 2 months apart (≥24 months of age). Boosters every 5 years if the risk persists (D01 p.26) | Covered: 11–19 catch-up and medical risk groups. Not covered: travel and occupational | Medical risk groups → doctor (immune defects). Post-exposure → doctor. MenB from age 25 is off-label (D01 p.25); ZH excludes off-label use |
| **RSV** | All ≥75; 65–74 with high risk; 18–64 with very high risk (D05 p.6, Table 3) | **Single dose**, ideally mid-October to mid-November; no booster currently recommended (protection ≥3 years) (D05 p.6–7) → **up to date** if any RSV dose is recorded | **Not covered for any non-pregnant adult**, whatever the age or risk (§4.20 p.21; D05 p.11) → "recommended, not reimbursed" | Pregnancy (32–36 weeks) → doctor. 15 cantons do not allow RSV in pharmacies |

### 5.3 "Show calculation" candidates
| Vaccine | Formula | Source |
|---|---|---|
| Diphtheria-tetanus | next = last dose + (10 years if age at last dose 16–24 or ≥65; 20 years if 25–64) | D01 p.14–15; D02 p.4 |
| TBE | next = last dose + 10 years (primary series complete) | D01 p.22 |
| COVID-19 | next = max(last dose or infection + 6 months, start of autumn season) | D01 p.30 |
| Herpes zoster | dose 2 = dose 1 + 2 months | D01 p.15 |

---

## 6. Open questions
- [ ] Final vaccine list: we go with the data pack's 8. Confirm with the GSK mentors at kick-off.
- [ ] Confirm how pre-2027 cantonal reimbursement statements (GE, TI) should be treated under the 2027 regime.
- [ ] Code the risk-condition checklists from the pages cited in 5.2 (D01 p.25, 27, 29; D02 p.7–8, 11, 17–18; D05 Table 3).
- [ ] Brand → vaccine mapping table for the brands that appear in booklets B1–B5. For pneumococcal it must also give the valency (PCV13/15/20/21, PPV23).
- [ ] Tetanus after injury: D03 p.4 allows pharmacists to give it without a medical order when basic immunisation is complete, but D02 p.4 says "nach ärztlicher Anordnung". Which applies?
- [ ] Define "this flu / COVID-19 season" for the status rule (D01 only says ideally mid-October onwards). Proposal: a dose given on or after 1 September of the current season counts.
- [ ] Meningococcal medical risk groups (asplenia, complement deficiency): we treat them as "doctor needed" (immune defect). Confirm.
- [ ] TBE: the canton input is the pharmacy's canton, but the rule depends on where the patient lives or stays. Ask "lives in Ticino?" only when it matters.
