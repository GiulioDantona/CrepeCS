---
name: paper-intake-form
description: "Decisions behind frontend/intake-form.html, the one-page pen-and-paper questionnaire for patients waiting in line"
metadata:
  type: project
---

On 2026-12-05 Alex210604 asked for a one-page paper form so people in the pharmacy queue can answer the first-form questions (requirements.md §1.3 Q1–Q10, no follow-ups) with a pen. Built as `frontend/intake-form.html` (served at `/intake-form.html?lang=de|fr|it|en`, printed from the browser).

Decisions:
- Same visual tokens and Source Sans 3 font as the patient handout (pdf-design/templates/impfstatus.html.j2), so the pharmacy's printed material looks like one family.
- No name field: a queue-number box instead, and a footer saying the sheet is not stored and is handed back (requirements §4.10, nothing stored).
- Q2 canton is not asked to the patient: it defaults to the pharmacy's canton, so it sits in a dashed "for the pharmacy" box with "booklet recorded" and staff initials.
- Booklet question has a 4th option "photo on my phone" (fits the QR upload flow).
- Vaccines named in lay words with the technical name as a small note; plus "don't know – check everything" and "other".
- Q5–Q10 as a yes / no / don't know grid with lay examples; "don't know" is explicitly encouraged so nobody guesses.
- Added the explainer language choice (DE/FR/IT/EN) because the patient explainer needs it.
- Fit check: measured page scrollHeight vs clientHeight in all 4 languages; DE is the longest and needed shorter wording ("± Polio", shorter reaction question).

Later the same day (front-end refinement, see [[frontend-refinement-decisions]]): the home page prints it in the chosen language (`?print=1` opens the print dialog), `/intake-qr.html` was an A4 poster with one QR code per language, and `/api/read-intake` lets Claude read a filled sheet (only certain, valid answers fill empty fields). On 05.12.2026 Giulio moved the questionnaire to a header link that opens it in the page language (no automatic print dialog; Print button and tab title stay in the page language), and removed the QR poster and the in-app reading button (branch design-revamp): sheets are printed in batches, not at every visit.

**Why:** Alex210604 wanted it professional but very user-friendly, one page only.
**How to apply:** when changing questions in requirements §1.3, update all 4 language blocks in the `T` object and re-run the overflow check in every language; the intake reader's schema and prompt (`backend/navigator/intake.py`) follow the same order of boxes. Keep the notranslate markers, see [[multilingual-pages-notranslate]]. Related: [[booklet-eval-harness]]
