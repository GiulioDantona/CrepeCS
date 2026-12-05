# Bug fixes and small changes

One entry per fix, newest first, so anyone can trace why the app behaves as it does. Each
entry says what was wrong, why it happened, what changed (files and functions), who asked for
it, and how it was checked. Add an entry in the same commit as the fix (rule in `AGENTS.md`).

---

## 2026-12-05 · Handout timeline: TBE showed one dose; plan every dose, pharmacy and doctor apart

**Reported by:** Marek, with a Neuchâtel test case (age 67, no TBE dose).

**Problem.** The handout recommended starting TBE (3 doses), but "What comes next" showed only
one TBE dose. Neither doses 2 and 3 nor the boosters after today's shots appeared (dT in 10
years, TBE after the series, flu and COVID-19 next autumn, RSV from 75). The "Now" stop mixed the
pharmacy shots with pneumococci, which the canton leaves to the doctor. And with 4 shots due
today, nothing said that this is allowed.

**Why.** The engine gives one `next_dose` per vaccine: for TBE with no dose, "now". Dose 2 only
becomes "next" once dose 1 is in the booklet. `timeline()` in `render/handout.py` drew "Now" plus
the future date of vaccines that were up to date, so nothing after a dose given today could
appear.

**Fix.**
- New `engine/plan.py` (`build_plan`, called at the end of `evaluate()`): replays the same
  pipeline, treating each due dose as given on its date, for 10 years plus the first dose after
  that. It re-checks not-recommended vaccines on each coming birthday. Facts about today only
  (fever, injury, recent COVID-19) count as "no" later. Result: `Evaluation.plan`, a list of
  `PlannedDose` (date, window end, here/doctor, series n/m, booster, season, single, citations)
  in `engine/models.py`.
- TBE dose 3 is now a window, 6 to 12 months after dose 1 (`NextDose` kind `range`, D01 p.22),
  in `vaccines.tbe()`.
- `render/handout.py` `timeline()` builds stops from the plan, split into a `here` and a `doctor`
  lane: now, then monthly within a year, then yearly. After a year each vaccine shows only its
  next dose. Flu and COVID-19 after their next season collapse into `timeline_yearly`.
  `same_day()` adds a line, when 2 or more shots are due here today, that they may be given at
  one visit, with its source untranslated (new citation `D01-p43-same-day`, new message
  `handout.same_day`, bundle rebuilt).
- Template `impfstatus.html.j2`: the timeline is a grid with lane rows. More than 5 stops wrap
  into a second row (`timeline_cols()` in `pdf-design/render.py`, one more block weight reserved
  in `pdfdesign.fit_last_page()`). New label words `tl.dose`, `tl.booster`, `tl.until` and
  `tl.yearly` in `pdf-design/labels/*.json`. `sample_meier.json` uses the new stop format.
- `render/explainer.py` `reminders()`: the calendar dates come from the plan (every dose within a
  year, then the next one of each vaccine).
- Docs: `design.md` §4 "Dose plan", data contract, §6 items 5–6, §12;
  `docs/system-design.html`, `counter-visit.html`, `frontend-backend.html`.

**Checked.** New `tests/test_plan.py`, 8 tests. B2 gets TBE 1/3 now, 2/3 on 05.01.2027, 3/3 on
05.06.2027 (by 05.12.2027) and a booster in 2037; pneumococci at the doctor today; RSV at the
doctor on the 75th birthday. Every planned dose of B2 and B5 is what the engine says on that date
once the earlier doses are given. Results with an open question are not planned. The new
timeline was rendered for B2 in DE and EN and looked at in the browser: 7 pages, no overflow.
B1 still has the reference's 3 pages. `pytest`: 139 passed. `evaluate()` on B1–B5: 8–14 ms.

---

## 2026-12-05 · Patient explainer: one PDF button, e-mail mock-up instead of "all dates to calendar"

**Reported by:** Marek.

**Problem.** The explainer had two buttons that both seemed to make a PDF. "PDF erstellen /
Create PDF" printed the A4 handout, while "Drucken oder als PDF speichern / Print or save as
PDF" printed the on-screen explainer. The two documents differ (see below), so the pharmacist
could not tell which one they would get. "Add all dates to calendar" was not useful at the
counter.

**Why they differ (kept as they are, on purpose).**

| | On-screen explainer | A4 handout (PDF) |
|---|---|---|
| Purpose | Talking to the patient at the counter | Something the patient takes home |
| Made by | `/api/explainer` → `render/explainer.py`, laid out by `app.js` | `/api/handout` → `render/handout.py`, fills the fixed template in `pdf-design/` |
| Which vaccines | Only those due and recommended (give here, postpone, doctor) | Every vaccine, sorted into five statuses (due, to clarify, optional, up to date, not needed) |
| Per vaccine | Four rows: Benefit, Risks, Worth it?, Process | Question-headed blocks: Why for you? How does it work? What can happen? What does it cost? |
| Also has | Later dates with a calendar file each | Lead sentence, timeline, every booklet entry as read, sources with dates, pharmacy sender, signature line |
| Layout | Screen page, follows the app's design | Fixed A4 design (Source Sans 3, petrol blue), designed once |

Both draw on the same catalog texts and the same engine result, so they never disagree on a
decision. They differ in scope and form.

**Fix.**
- One print button. `ui.handout` now reads "Print or save as PDF" (DE "Drucken oder als PDF
  speichern", FR, IT likewise) and still calls `openHandout()`, which prints the A4 handout in
  a new tab. The button that called `window.print()` on the explainer is gone, and so is the
  message key `ui.print`. The on-screen explainer itself is unchanged.
- "Add all dates to calendar" (`ui.ics_all`) is removed. The calendar link next to each later
  date in the list stays.
- New e-mail form under the buttons (`emailForm()` in `app.js`, `.explainer__email` in
  `app.css`): an address field and "Send". It is a mock-up, decided by Marek: pressing Enter or
  Send only shows "Prototype: no e-mail was sent to … The address is not stored." The address
  never leaves the page (no request), so the "nothing is stored" rule holds. New keys
  `ui.email_label`, `ui.email_placeholder`, `ui.email_send`, `ui.email_mock`,
  `ui.email_invalid` in all four languages.

**Checked.** In the browser: one print button, the e-mail note appears on Enter, no request goes
out, no console errors. `pytest` passes.

---

## 2026-12-05 · Follow-up questions: after the last answer the page stayed far down

**Reported by:** Marek.

**Problem.** Answering the last follow-up question folds the section into its bar ("All
follow-up questions answered"), as intended. Folding removes the answered rows, so the page
got much shorter, and the pharmacist was left scrolled far below the section, in the middle of
the results.

**Fix.** `bringFollowupsIntoView()` in `frontend/app.js`. `trackQuestions()` sets
`S.fu.justFolded` when everything has just been answered. After the next `render()`,
`evaluateNow()` scrolls the follow-up section to the top of the screen. Clicking the bar to fold
does the same. It scrolls only when the section's top is above the screen, so a fold that is
already in view never jumps.

**Checked.** Demo booklet B3 in a 1024 × 420 window: scrolled down, answered the last question
with a real click. The folded bar landed at the top of the screen with the results right
below. No console errors. `pytest`: 131 passed.
