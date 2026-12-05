---
name: paper-intake-form
description: "Decisions behind frontend/intake-form.html, the one-page questionnaire for patients waiting in line (paper or phone), and its single QR poster"
metadata:
  type: project
---

On 2026-12-05 Alex210604 asked for a one-page paper form so people in the pharmacy queue can answer the first-form questions (requirements.md §1.3 Q1–Q10, no follow-ups) with a pen. Built as `frontend/intake-form.html` (served at `/intake-form.html?lang=de|fr|it|en`, printed from the browser).

Original decisions (still valid):
- Same visual tokens and Source Sans 3 font as the patient handout (pdf-design/templates/impfstatus.html.j2), so the pharmacy's printed material looks like one family.
- No name field; a footer says the sheet is not stored and is handed back (requirements §4.10, nothing stored).
- Vaccines named in lay words with the technical name as a small note; plus "don't know – check everything" and "other".
- Q5–Q10 as a yes / no / don't know grid with lay examples; "don't know" is explicitly encouraged so nobody guesses.
- Fit check: measured page scrollHeight vs clientHeight in all 4 languages; DE is the longest.

Same day, front-end refinement (see [[frontend-refinement-decisions]]): the home page prints it in the chosen language (`?print=1` opens the print dialog) and `/api/read-intake` lets Claude read a filled sheet (only certain, valid answers fill empty fields).

Same day, customer feedback written by Sabrina Baloul, implemented on Alex210604's request (branch `customer-feedback`):
- Removed: the "your number" box, the explainer-language question (the patient already chose the sheet's language, which now sets the explainer language), the "your vaccination booklet" section, and the dashed "for the pharmacy" staff box.
- Answers are given by filling the whole box in black (the "how" line shows a filled sample); the reader counts a clearly filled, crossed or ticked box, and anything partial or double as not certain.
- "About you" now asks the canton the patient lives in. Claude's choice, not discussed: it is shown to the pharmacist as a note and never replaces the visit's canton, because requirements §1.3 Q2 means the pharmacy's canton (cantonal rules). Ask the team before changing that.
- New last section "Additional information" with 3 write-in lines (6.5 mm high so DE still fits A4).
- `/intake-qr.html` is one A4 poster with ONE QR code to `/intake-form.html` (no language) and a "scan now" appeal in DE/FR/IT/EN. Opened without `?lang`, the page shows a 4-button language chooser, then the questionnaire in a phone layout. The phone view is display-only: nothing is submitted or stored, so the appeal says "prepare your answers while you wait".

**Why:** Alex210604 wanted it professional but very user-friendly, one page only; Sabrina Baloul's feedback cut everything the patient does not need to answer.
**How to apply:** when changing questions in requirements §1.3, update all 4 language blocks in the `T` object and re-run the overflow check in every language (spare at 2026-12-05: DE 0.7 mm); the intake reader's schema and prompt (`backend/navigator/intake.py`) follow the same order of boxes. Keep the notranslate markers, see [[multilingual-pages-notranslate]]. Related: [[booklet-eval-harness]]
