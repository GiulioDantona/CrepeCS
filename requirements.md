# The Trusted Vaccine Navigator – Requirements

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
| Health information | See 1.2. Every question offers yes / no / unknown. |
| Requested vaccination(s) | Optional. If empty, evaluate all 8 vaccines. If filled in, show the requested ones first and still list the others that are due. |
| Language | Language of the pharmacist interface: DE, FR (mandatory), EN, IT (bonus). |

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
- Chronic diseases and other risk-group conditions, as listed in D01 for influenza, COVID-19, pneumococcal, shingles and RSV. Extract the exact list from D01; do not invent it.
- Residence or travel in TBE risk areas
- Occupational or other exposure (e.g. healthcare worker, close contact with infants for pertussis), as defined in D01

Only questions that matter for the vaccines being evaluated are asked (see 1.3).

### 1.3 Follow-up questions (backend logic)
- The backend is a **deterministic rules engine**. For each vaccine, the rules declare which facts they need (age, canton, dose history, health facts).
- After the first submission, the engine finds the facts that are still unknown and **would change the answer**. The frontend asks only those, in a fixed logical order: gates first, then recommendation drivers.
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
| Next dose date | Date, or "now". Has a "Show calculation" button (see 4.3). |
| Pharmacy permission | Allowed here · Follow-up doses only · Doctor needed |
| Insurance (OKP) | Covered · Medical order needed · Not reimbursed · Unknown |
| Why | 1–2 plain sentences |
| Sources | See 4.1 |
| Warnings | E.g. cantonal source is old or pharmaSuisse-only, sources conflict, a booklet entry is uncertain |

Layout: one row per vaccine, readable at a glance (due or not → which vaccine → allowed here or doctor → why).

---

## 2. Part A – Patient explainer
- After the decision, generate a **short, neutral, plain-language** explanation: which vaccines are due, which can be given today, and which need a doctor and why.
- **Language chosen separately** from the pharmacist interface (the patient's language may differ): DE, FR, and EN/IT as a bonus.
- Show it on screen, plus a **PDF with a print option**. The PDF is generated on the fly and never stored.
- No brand names, no promotion, no diagnosis. Include no personal data beyond what the pharmacist chooses to add.
- Optional (bonus): next-dose reminder as a downloadable calendar file (.ics), generated on the device and not stored on the server.

---

## 3. Part B – Booklet reader
- The pharmacist **photographs or uploads** the booklet pages (multiple double-page photos per booklet).
- The tool extracts every entry: vaccine, date, and dose number if present. It handles handwriting, French and German entries, and **brand names**, which a coded brand → vaccine table maps to the generic vaccine.
- Entries that can't be read with certainty are **marked as uncertain**, never guessed.
- The result is shown as an **editable list** for the pharmacist to check and correct. The confirmed list becomes the vaccination history for the counter assistant.
- Status per vaccine: up to date / booster due / catch-up needed / information missing (computed by the rules engine, not by the image-reading model).

---

## 4. Must-have requirements

### 4.1 Sources for every answer
Every coded rule carries a citation: document ID (from `Sources_metadata.xlsx`), page or section, the **exact passage**, the document version and date. The answer shows the citations for every rule that fired.

### 4.2 "I don't know"
If the data doesn't answer the question, say so explicitly and tell the pharmacist where to check (document and section, cantonal office, or doctor). A wrong answer is worse than no answer.

### 4.3 Show calculation
At least two vaccines (planned: **dT(pa) booster** and **TBE booster**; **shingles** if time allows) get a "Show calculation" button. It shows the last dose date, the interval rule applied and its source, and the resulting next dose date.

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
Work only with the fictional data provided. Nothing is stored: no database of patients, no logs with personal data, PDFs and calendar files generated on the fly.

---

## 5. Open questions
- [ ] Final vaccine list: we go with the data pack's 8. Confirm with the GSK mentors at kick-off.
- [ ] Confirm how pre-2027 cantonal reimbursement statements (GE, TI) should be treated under the 2027 regime.
- [ ] Extract the exact risk-group lists and intervals per vaccine from D01, with page references.
- [ ] Brand → vaccine mapping table for the brands that appear in booklets B1–B5.
