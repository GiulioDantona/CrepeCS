---
name: frontend-refinement-decisions
description: Decisions of the 2026-12-05 front-end refinement (palette only, red/dark/grey tones, follow-ups stay in place, WHY panel, paper questionnaire reading); full log in docs/frontend-refinement.md
metadata:
  type: project
---

Branch `frontend-refinement`, 2026-12-05. Full decision log with [TEAM]/[CLAUDE → TEAM]/[CLAUDE] tags: `docs/frontend-refinement.md`.

- The frontend only displays what the engine returns; it never computes dates, intervals or statuses (team rule). Calculation cites missing from `r.sources` are added in `render/text.py`, not in the engine.
- Colours: only the 8 values at the top of `frontend/app.css`. Red = act today (Due, Booster due, Catch-up, Information missing — D1 by Alex210604; verdict Give here); dark bold = a person decides (Doctor, Postpone, Open, Answer the questions); grey = the rest.
- WHY before next: Alex210604 said the important part is showing why something is due now, from the backend's rule; the next-dose preview (D5) was not built. The "Due?" text opens the engine's calculation steps + exact quotes, or its reason sentences when there is no calculation.
- Follow-up questions never move once shown; answered rows stay grey in place; new ones go to the bottom.
- Paper questionnaire (intake-form.html): readable by Claude via `/api/read-intake` with the booklet's accuracy rule (only certain and valid values, only into empty fields). Its later reshaping is in [[paper-intake-form]].
- Customer feedback (Sabrina Baloul, built on Alex210604's request, branch `customer-feedback`): under 11 the visit is blocked at the date-of-birth step (no results, no PDF); doubtful booklet rows that need no choice get a "Confirm" button next to "Change". Log in `docs/frontend-refinement.md` §7.

**Why:** the pharmacist must trust what is on screen and click without rows jumping.
**How to apply:** new UI follows these tones and never derives a date in JS; see [[frontend-design-guidelines]] and [[system-design-proposal]].
