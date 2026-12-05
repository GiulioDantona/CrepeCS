# Front-end refinement: follow-ups, colours, calculation, paper questionnaire

What changed on branch `frontend-refinement` (2026-12-05), **who decided what**, and what was
verified and how. Same tags as [`phone-upload-and-tunnel.md`](phone-upload-and-tunnel.md):

| Tag | Meaning |
|---|---|
| **[TEAM]** | Decided by the team (in the task prompt, or by Alex210604 when asked). |
| **[CLAUDE → TEAM]** | Proposed by Claude, approved by Alex210604 before it was built. |
| **[CLAUDE]** | Decided by Claude while implementing, **not discussed**. Review these first. |

Hard rules from the task, all kept [TEAM]: no change to `backend/navigator/engine/`; the
frontend only displays what the engine returns and never computes a date, interval or status;
only the palette at the top of `frontend/app.css`; meaning is always carried by text as well;
every new UI text in DE/FR/IT/EN.

---

## 1. Follow-up questions stay in place

| Decision | Where | Tag |
|---|---|---|
| Every question shown in a visit is remembered (`S.fu.seen`) and reset by "New visit". The server still returns only unanswered questions; the page keeps the others. | `app.js` `trackQuestions` | [TEAM] |
| An answered row stays where it was, grey, **same height**, still changeable (radios stay live). | `.fu-row--done` | grey: [TEAM]; same height instead of a smaller row: [CLAUDE], so nothing below moves |
| A question that is no longer asked because of another answer stays in place, greyed, with "No longer needed". | `questionState` "moot" | [CLAUDE] |
| New questions go to the very bottom. A change of kind (fact → entry date) starts a new table below, so a new question never lands above an existing one. | `renderFollowups` | bottom: [TEAM]; one table per run of the same kind: [CLAUDE] |
| Grey bar "Answered questions (n)" with ▸/▾, a button with `aria-expanded`. It is there from the start (disabled at 0), so its appearance never pushes rows down. | `.fu-bar` | bar: [TEAM]; always present: [CLAUDE] |
| Folding hides only the rows answered at the moment of folding; a row answered later stays visible until the next fold. | `S.fu.hidden` | [TEAM] ("do not fold a row away at the moment it is clicked") |
| When everything is answered, the whole section folds into the bar; a new question unfolds it. | `trackQuestions` | [TEAM] |
| Column widths are measured once after the first render, then locked (`table-layout: fixed` + `<colgroup>`); a window resize measures again (debounced 200 ms). | `lockFollowupWidths` | [TEAM]; 200 ms: [CLAUDE] |
| Entry-date questions use the same rows; the chosen date now shows as checked. | `renderEntryQuestion` | [TEAM] |
| "Show the official list" opens the list in its own full-width row under the question (button with `aria-expanded`, stays open while answering), not inside the last column. Fix for a bug Alex210604 reported: once the widths were locked, the list was squeezed into the ~107 px last column, cut off, and the row grew very tall. On a phone the list sticks to the left edge and fits the table box (container query). | `renderFactQuestion`, `.fu-list` | report: [TEAM]; full-width row: [CLAUDE] |

## 2. Colours

| Decision | Tag |
|---|---|
| Booklet statuses Due, Booster due, Catch-up needed → red (`--primary`); the others grey (`--text-2`). | [TEAM] |
| D1: "Information missing" → **red**. | [TEAM] (Alex210604) |
| Results "Here today?": Give here → red; Doctor needed, Postpone, Open, Answer the questions → dark bold (`--text`); Not yet, Nothing due → grey. | [TEAM] |
| D2: removing the extra colours (`--info`, `--ok`, `--warn`, `--err`, `--focus` and the raw hex values). | [CLAUDE → TEAM] |
| D3: warning callout `--primary` rule on `--primary-50`; info callout `--text-2` rule on `--bg-2`; uncertain booklet row `--primary` rule on `--primary-50`, its text in `--primary-700`; doctor card 2 px `--text` border, title bar `--text` with white text. | [CLAUDE → TEAM] (as in the preview) |
| Error texts and borders use `--primary-700` (was `--err`). | [CLAUDE] |
| Keyboard focus: 3 px `--primary-700` outline (was a yellow `--focus` ring with a dark halo). | [CLAUDE] review: the yellow ring was easier to spot on red buttons |
| Grey statuses are regular weight, so dark and red stand out. | [CLAUDE] |

Check: `grep` over `app.css` finds only the 8 palette values.

## 3. Why is it due: the calculation one click away

| Decision | Where | Tag |
|---|---|---|
| When the engine returns `r.calculation`, the next-dose text in "Due?" is a button (`aria-expanded`, dotted underline, small "Show calculation"). It opens a panel under the row: readable rule name, the engine's reason sentence for that rule, the steps from `calculation.text`, the result, and the exact quotes for `calculation.cite` (rendered with `renderSource`). | `dueCell`, `renderCalculation` | [TEAM] |
| D4/D5: "you need to tell WHY it is due today or in a week or whatever based on the calculation rule … the rules have to be fixed and in the backend, you only focus on the displaying". So: without a calculation but with engine reasons, the same button reads "Show the reason" and lists the engine's reason sentences, each with its quotes. With neither, plain text, no fake calculation. | same | [TEAM] (Alex210604) |
| D4: the calculation moved out of "Details" (only one place); the raw rule id is no longer shown anywhere; 10 readable `calc_rule.*` names in 4 languages instead. | `renderDetails` | moving it: [CLAUDE]; readable names: [TEAM] |
| D5 next-dose preview: **not built** ("a plus but not the important one"). | — | [TEAM] |
| The renderer now also lists the calculation's own cites in `r.sources` (COVID-19 cited `D01-p16-covid-6-months` and `D01-p30-covid-interval` only there, so its panel had no quotes). Display only, in `render/text.py`, not in the engine. | `Renderer.result` | [CLAUDE] |
| Open panels stay open while the results update (`S.openCalc`). | | [CLAUDE] |
| On a narrow screen the panel sticks to the left edge and fits the screen while the wide results table scrolls sideways. | `.calc-panel` | [CLAUDE] |

## 4. Paper questionnaire: print, QR poster, read a filled one

The questionnaire itself (`frontend/intake-form.html`, one A4 page per language) came from the
"Backend interaction plan" session; this branch only adds `?print=1`.

| Decision | Where | Tag |
|---|---|---|
| Home page box "Paper questionnaire": language select (Deutsch, Français, Italiano, English, each in its own language) + "Print questionnaire", which opens `/intake-form.html?lang=xx&print=1` in a new tab; that page opens the print dialog once, after its fonts. | `intakeBox`, `intake-form.html` | [TEAM]; a link in a new tab rather than a pop-up: [CLAUDE] |
| "QR codes to put up": `/intake-qr.html`, one A4 poster with 4 QR codes (`/api/intake-qr`), each labelled in its own language. Codes are built from `PUBLIC_BASE_URL` or the address the page was opened from; on localhost the page warns that phones cannot reach it. Marked `notranslate`. | `intake-qr.html`, `api.py` | poster: [TEAM]; localhost warning: [CLAUDE] |
| "Read a filled questionnaire": a photo goes to `POST /api/read-intake`; Claude Opus (same call as the booklet reader, high effort, structured output) transcribes the ticks, the birth date and the staff-line canton, each with a "certain" mark. | `intake.py`, `booklet/reader.py ask_claude` | [TEAM] |
| Accuracy rule as for the booklet: only certain **and valid** values are filled in (an impossible or future birth date, an unknown canton code is not). Everything doubtful is listed "Check on the sheet and enter by hand" with what was read; empty answers are listed as blank. | `normalise_intake` | [TEAM] rule; "valid" check: [CLAUDE] |
| Only empty fields are filled. A field the pharmacist already answered differently is not changed and is listed ("already entered differently"). The canton from the sheet replaces only the pharmacy default from Settings. | `applyIntake` | [CLAUDE] |
| The booklet answer ("at home", …), "please check everything" and the "Other:" text are shown as notes, not mapped to fields. | `renderIntakeResult` | [CLAUDE] |
| No name is read: the sheet has no name field, the schema has none (tested), and the prompt says not to transcribe names, initials or ticket numbers. Nothing is stored. | `intake.py` | [CLAUDE] |

## 5. Found, reported, not fixed (engine, out of scope)

Both confirmed by Alex210604; left for a rules change [TEAM]:

- COVID-19 `season_window` step label is misleading: B1 shows "Start of the vaccination window
  → 10.01.2022" (the interval date, not a season start).
- Influenza and COVID-19 show "Booster due" for a first-ever dose.

## 6. Verified (2026-12-05)

- `pytest`: 64 passed, including `test_bundle_is_current` (bundle rebuilt). New
  `tests/test_intake.py` (7 tests): certain values filled, doubtful and impossible values never
  filled, blanks listed, no name field, endpoint with a stubbed reader and the 503 path, QR
  endpoint in 4 languages.
- Bundle diff against `main`: only `messages` (DE/FR/EN/IT) and `knowledge_version` (its hash)
  changed; no rule data.
- Browser (built-in pane, reference date 05.12.2026, demo B1–B5, first form all "No", follow-ups
  answered top to bottom with "No" or the first date):
  - 1440 px, B1–B5: 0 buttons moved after any answer (positions of every radio compared before
    and after each click); the section folded into "All follow-up questions answered (n)" after
    the last answer; no "null"/"undefined" in any panel; no sideways page overflow.
  - Narrow pane (375 px emulation, page reported 577 px), B1, B3, B5: same results; tables locked.
  - B1 TBE: "Show calculation" → "Tick-borne encephalitis: booster every 10 years", "Last dose:
    19.01.2016 / + 10 years → 19.01.2026", "Result: 19.01.2026", quotes D01 p. 22 and D02 p. 14.
  - Status tones on the booklet page and verdict tones on the results matched §2 for all five cases.
  - QR page: 4 codes with the right URLs, localhost warning shown.
  - Official list (fix, B1, 1440 px and phone width): list as wide as the table (2 columns on
    desktop), inside the table box on the phone; opening it does not move its own row; with the
    COVID-19 list open, answering all 8 questions top to bottom moved no button.
- **Not verified**: reading a real photo of a filled questionnaire (the preview server had no API
  key); the print dialog from `?print=1` (the pane does not show print dialogs); screen readers.
