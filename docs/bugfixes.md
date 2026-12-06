# Bug fixes and small changes

One entry per fix, newest first, so anyone can trace why the app behaves as it does. Each
entry says what was wrong, why it happened, what changed (files and functions), who asked for
it, and how it was checked. Add an entry in the same commit as the fix (rule in `AGENTS.md`).

---

## 2026-12-06 · Questions and results: every click jumped to the top

**Reported by:** Marek: on "Questions and results", whatever he clicked, the page went back to
the top. Wanted: scroll only when the answered questions fold away, otherwise never.

**Cause.** Not found for certain. No code scrolls on a normal click: the only deliberate
scrolls are a step change, opening the patient explainer, and `bringFollowupsIntoView()` after
folding. Every answer re-draws the whole page (`render()` replaces `#app`), and a browser can
lose its scroll position on such a redraw; the built-in Chromium pane did not show the jump
with real clicks (answers, Details, with and without the explainer open), so it is most likely
browser-specific (e.g. Safari).

**Fix.** `frontend/app.js` `render()`: on a redraw that stays on the same step, the window's
scroll position is read before and set back after (`S.renderedStep` tracks the step drawn
last). Step changes still start at the top; folding still brings the folded bar into view,
because `bringFollowupsIntoView()` runs after the redraw.

**Checked.** Built-in browser, 1280 x 800, B1 demo: three answers from mid-page (y 137, 205,
270) and a Details toggle at y 1672 left the page where it was; folding from 680 px below the
section brought it back to the top of the screen. Not checked in Safari.

## 2026-12-06 · Photo picker label follows the interface language

**Reported by:** Sabrina Baloul.

**Problem.** The booklet photo picker showed “Elegir archivo” on Spanish Chrome even
after switching PointVaccin to another language.

**Cause.** Chrome renders the visible label of a native file input in its own language.

**Fix.** `dropZone()` in `frontend/app.js` displays a translated label for the native file
input, which still handles multiple images and keyboard activation. `frontend/app.css`
shows keyboard focus on the visible control. The drop zone still accepts dragged photos.

**Checked.** Switched between all four interface languages in Chrome and verified the
visible labels. All 16 frontend and upload tests passed.

---

## 2026-12-06 · Pharmacist briefing: handover note, more room, better titles in all languages

**Reported by:** Marek: "two pages is ok for the pharmacist thing. it shouldn't be completely
cramped. Also make a field when pressing on the button … so the PA can write a comment …
this comment field should be on the pharmacist thing. 'Übergabe an die Apothekerin / den
Apotheker' sounds really unelegant. also make sure that the document can get rendered
correctly in all the 4 languages".

**Problem.** To fit one A4 sheet the previous redesign had shrunk the type to 8–8.5 pt with
tight rows and three narrow question columns. There was no way for the assistant to pass on
anything the app does not ask. The German, French and Italian titles used slashed gender forms
("Übergabe an die Apothekerin / den Apotheker", "au/à la pharmacien·ne", "al/alla").

**Fix.**
- Note: the results' briefing button now opens a "Handover note (optional)" field
  (`frontend/app.js` `toggleBriefingForm()`, `briefingForm()`, state `S.briefing`, cleared by
  `newVisit`; `app.css` `.briefing-form`, `.textarea`) with "Print briefing" and "Cancel".
  `openBriefing` sends `note`; `api.py` `BriefingRequest.note` (max 2000 characters);
  `render/briefing.py` `briefing(..., note)`; the template prints it as written (line breaks
  kept, escaped) in a grey "Handover note" box above "Check first". Never stored.
- Room: `briefing.html.j2` back to the app's proportions (9.5 pt body, 20 pt title, 13 pt
  section heads, 2 mm cell padding, questions in two columns with the choices under each
  question). It flows onto more sheets: table heads repeat, signatures and footer stay
  together (`.end`).
- Words: titles "Übergabeblatt Impfberatung", "Fiche de transmission – vaccination", "Scheda di
  consegna – vaccinazione" (button "Übergabeblatt", "Fiche de transmission", "Scheda di
  consegna"), "Intern – nicht für die Kundschaft" and the like, "Übernommen von" without
  "(Apotheker/in)", "Kasse / nächste Dosis"; new `brief.note_title`; catalog
  `ui.briefing_note_label`, `ui.briefing_note_hint`, `ui.briefing_print`, 4 languages; bundle
  rebuilt (messages only).
- Docs: design.md (API line, §6 item 7), requirements.md, pdf-design/README.md,
  docs/counter-visit.html, docs/frontend-backend.html.

**Checked.** `pytest`: 192 passed (new: note printed as written and escaped, no box without a
note, API takes the note and refuses more than 2000 characters). Test server on port 8001:
results → button opens the field, focus in it; typed note → "Print briefing" builds the page
with the note (print window stubbed: the pane blocks pop-ups from automated clicks). B2 in
DE/FR/IT/EN: no catalog keys, no English words on the other pages, right `lang`, French
non-breaking space before "?", hyphenation by language. Printed with headless Chrome: B2 two
sheets in DE and FR, table head repeated on sheet 2; B3 (17 booklet entries) three sheets.

---

## 2026-12-06 · Pharmacist briefing redesigned in the app's look; questions with their choices

**Reported by:** Marek: "I don't like the pharmacist briefing at all. It should be hold really
close to the design of the website … write the questions out in a reduced form with the answer
possibilities and what the patient chose as bullet points."

**Problem.** The briefing used the client handout's print style (Source Sans, petrol accent,
thin grey rules, a framed box), so it looked like a different product. Answers were a two-column
"question … answer" list without the choices, and "Check first" repeated the same open reason
once per vaccine (four identical "Fever, acute illness: Clarify …" lines).

**Fix.**
- `pdf-design/templates/briefing.html.j2` rewritten with `frontend/app.css` colours and font
  stack: PointVaccin logo and prototype tag in the header, h1 and lead line as on the screens,
  "Check first" as the red warning callout (grey when nothing is open), decisions with the
  app's status marks (red give here; dark doctor, postpone, open; grey otherwise) and results
  table heads, requested vaccines with the red rule, booklet rows unsure in light red with a red
  rule, entry text in the mono font. Both signature lines at the bottom.
- Questions and answers: every question as a bullet in short form ("Pregnant?"), its choices
  Yes / No / I don't know drawn like the app's radio buttons, the chosen one filled and bold
  (red when a safety question is yes or unknown); safety questions first, three columns.
- `render/briefing.py`: `answers()` adds `options` (all choices, `chosen`) and `ask`;
  `check()` gives one line per open reason with every vaccine it holds up; `document` gets
  `prototype_tag`. `render/pdfdesign.py` `render_briefing(data, base_url)` passes the app's
  address for the logo (the page opens in a blank print window), `api.py` passes it.
- Labels: new `brief.question` ("{question}?", French with a non-breaking space),
  `brief.section.answers` now "Questions and answers", 4 languages.
- Docs: design.md §6 item 7, requirements.md, pdf-design/README.md, docs/counter-visit.html.

**Checked.** `pytest`: 191 passed (new: choices and chosen answer, one line per open reason;
the API test now checks the absolute logo address). Test server on port 8001 (port 8000 belongs
to another session), B2 in EN/DE/FR/IT: looks like the app's screens, logo loads; content height
measured against A4 (274 mm inside the margins): B2 fits one sheet in all four languages; with
an unsure entry and an open safety answer German runs about 12 mm onto a second sheet, as long
booklets did before.

---

## 2026-12-06 · Dose number counted from the dates was missing from the edit form

**Reported by:** Marek (screenshot, B1 "DiTePer + Polio" 16.06.1992): the row says "dose 1 of
3 (from the dates)", but "Change" opens an empty "Dose number" field ("Only if written in the
booklet"), so the number reads like a comment instead of a value you can correct.

**Cause.** `renderDoseEdit` filled the field from `d.dose_no` only, which is set just for a
number written in the booklet; the counted number lives in `series` from `/api/evaluate`
(`booklet/series.py`). There was no way to set or clear "booster" either.

**Fix.** `frontend/app.js`: new `seriesOf()` / `shownDose()` (also used by `doseLabel`), so
the form shows what the row shows: the number in the field, plus a new "Booster dose" tick
box. On save: unchanged and counted from the dates → stays counted (still follows a corrected
date); changed → `dose_no` (with the series length kept as `dose_of`) or `booster`, as if
written in the booklet; both emptied → counted again. Catalog: `ui.edit_dose_no_hint` reworded
("Filled in from the booklet or counted from the dates. Correct it if it is wrong."),
new `ui.edit_booster`, 4 languages; bundle rebuilt (messages only). design.md §6 item 4 and
docs/counter-visit.html updated.

**Checked.** Demo server, B1, row 16.06.1992: the form shows 1 and the box unticked; saved
unchanged → "dose 1 of 3 (from the dates)"; changed to 2 → "dose 2 of 3"; booster ticked →
"booster" (reopened: box ticked, field empty); both cleared → "dose 1 of 3 (from the dates)"
again. `pytest`: 191 passed.

## 2026-12-06 · Pharmacist briefing: a second printed page for the handover

**Asked by:** Marek: an assistant runs the questionnaire with the client, then a second
document lets the pharmacist take over faster. Decided: for a handover straight after (so no
re-asking), printed page, a second template, no QR code to reopen the case.

**Change.** New button "Pharmacist briefing" on the results (`frontend/app.js`
`openBriefing`, same print path as the handout; sends the ids of entries the assistant
confirmed or typed in). New `POST /api/briefing` (`api.py` `api_briefing`), data from the new
`render/briefing.py` `briefing()`: check first (safety answers yes/unknown, general warnings,
open results, unsure and confirmed booklet entries), the decision per vaccine in action order
with today's dose from the dose plan, the reason, insurance or next date, every answer (safety
questions first), the booklet as read. Template `pdf-design/templates/briefing.html.j2`
(no literal words), its words `brief.*` in `pdf-design/labels/*.json`,
`render.py` `build_briefing_context()`, `render/pdfdesign.py` `render_briefing()`. Catalog:
`ui.briefing`, `ui.briefing_failed` (4 languages), bundle rebuilt (messages only).

**Checked.** New `tests/test_briefing.py` (12 tests: B2 order and doses, check-first contents,
unsure entry, answers, no booklet, template has no words, all label keys exist, one language
per page for every demo booklet in DE/FR/EN/IT, API). `pytest`: 189 passed. Rendered B2/B3/B1
in EN/DE/FR/IT and looked at B2: fits one A4 sheet (256 of 276 mm), B3 (17 entries) runs onto
a second. In the app (B2 demo, test server on port 8001): button shown on the results, the
request returns the page; the pane blocks pop-ups from automated clicks, so the print dialog
itself was not opened by me.

---

## 2026-12-06 · Separate the status and vaccination columns in the PDF

**Requested by:** Sabrina Baloul.

**Problem.** The French label "À faire maintenant" reached the next column, making
it look attached to the vaccine name.

**Fix.** The A4 overview template widens the status column, adds right padding, and
lets long labels wrap beside their symbol. All status labels share the same left edge.

**Checked.** Printed B1 through Chrome and inspected the French A4 PDF. The full label
fits on one line with roughly 6 mm of space before the vaccine name. All four language
versions retain column spacing, and all 14 handout tests pass.

---

## 2026-12-06 · Emphasise vaccine status and doses due now

**Requested by:** Sabrina Baloul.

**Problem.** The status and "Now" date in the "Due?" column were hard to pick out.

**Fix.** `renderResultRows()` shows each vaccine status in bold. `dueCell()` also puts
the date text in bold when the server reports a dose due now. Future dates use the
existing muted text style.

**Checked.** In Chrome at 1280 px and 390 px, B5 showed bold status and due-now text,
regular future dates, and the same column positions after an answer changed.

---

## 2026-12-06 · Separate the information button from the dose date

**Requested by:** Sabrina Baloul.

**Problem.** The dose date was underlined inside the button, and the patient's "Later
dates" list gave no context for how to use those dates.

**Fix.** `dueCell()` and `frontend/app.css` display the date as plain text and underline
the separate "More information" button. `openExplainer()` labels future dates as
estimates, explains the assumption about earlier doses, and tells the patient who to
ask about timing. The heading and note follow the selected patient language.

**Checked.** Chrome at 1280 px and 390 px: the date has no underline, the button is
underlined and opens its panel, and the future-dose note follows the patient language
in DE, EN, FR and IT even with the pharmacist interface in English.

---

## 2026-12-06 · Results labels and manual folding of follow-ups

**Reported by:** Sabrina Baloul.

**Problem.** Requested vaccines had a red stripe beside the vaccine name. The last
follow-up answer folded the questions automatically, and updating an open patient
explanation could scroll the browser away from the questions. The results footer also
showed the internal rule bundle version beside the calculation time.

**Fix.** `renderFollowups()` folds only on a pharmacist click. `trackQuestions()` keeps
reopened questions visible, and `evaluateNow()` refreshes an open patient explanation
without scrolling to it. In the results, requested vaccines have their text label, the
dose-date control reads "More information" for either reasons or calculations, and the
footer displays the calculation time. These labels are set in `frontend/app.js` for all
four interface languages. The source and version remain available in the evaluation data.

**Checked.** In Chrome at 1280 px and 390 px, the last answer stayed visible, manual
folding and reopening still worked, and the live explainer did not scroll the page.
Checked the requested label, dose information panel and timing footer in the same flow.

---

## 2026-12-06 · Stable results columns while answers change

**Reported by:** Sabrina Baloul, after switching between "No" and "I don't know".

**Problem.** Result cells with longer verdicts or explanations changed the widths of the
six columns, moving their headings. Updating the table also reset its horizontal scroll.

**Fix.** `renderAssess()` declares the result columns; `frontend/app.css` gives them fixed
proportions and aligns each heading with its text. `render()` restores the table's horizontal
scroll position after an update, and the details and calculation panels still fit on narrow screens.

**Checked.** Chrome at 1280 px and 390 px: the headings stayed in place through "No" to
"I don't know" in the initial form and follow-up questions. The mobile table retained its scroll
position, and the details panel fit inside the visible area.

## 2026-12-06 · Remove patient calendar download buttons

**Requested by:** Sabrina Baloul.

**Fix.** `openExplainer()` in `frontend/app.js` lists upcoming dates as text and the browser no
longer builds `.ics` downloads. The explainer API still returns its existing reminder data.

**Checked.** Chrome with demo booklet B2 showed future dates on desktop and mobile without
calendar download buttons. The calendar picker next to the date of birth remained available.

---

## 2026-12-06 · PointVaccin logo in the headers and on the slides

**Reported by:** Marek: "Logo is pushed now" (Sabrina's `output/branding/logo-pointvaccin.png`,
commit 9d35716), to be used everywhere so the branding is coherent.

**Problem.** After the rename the header and the slides showed the name as plain text; the new
wordmark logo was only in `output/branding/`.

**Fix.**
- Pages: `frontend/brand/logo-pointvaccin.png` (567 x 120, scaled down from the 1687 x 357
  original so the page loads fast) replaces the text name in the header of `frontend/index.html`
  and `frontend/m.html` (phone upload) as `<img class="brand__logo" alt="PointVaccin">`.
  `app.css`: `.brand__name` replaced by `.brand__logo` (40 px high, -8 px left to offset the
  logo's own white margin). `m.js` sets the alt text from `ui.app_name` instead of the text.
- Presentation `output/pptx/vaccine-navigator-presentation-template.pptx`: the logo is in
  `ppt/media/logo-pointvaccin.png` and placed on all five slides where the name was: the title
  text on slide 1 and the "Product name" text on slides 2-4 are replaced by the logo; slide 5
  gets it above the closing text.
- The A4 handout and the paper questionnaire stay without the logo: their sender is the
  pharmacy (design.md §6).

**Checked.** `pytest`: 177 passed. Browser at 1280 px: logo loads (natural width 567, shown
40 px high), alt "PointVaccin", tab title "PointVaccin"; phone page HTML carries the logo.
Slides 1, 2 and 5 rendered with Quick Look: logo in place, no leftover name text.

---

## 2026-12-06 · New name PointVaccin; the red "+" badge removed

**Reported by:** Marek: "there is a weird + left of 'Vaccine Navigator' … replace it with
PointVaccin everywhere".

**Problem.** The header showed a red circle with a "+" (`.brand__mark`) and the name "Vaccine
Navigator", translated per language ("Impf-Navigator", "Navigateur vaccinal", "Navigatore
vaccinale"). The presentation had the same badge and name.

**Fix.** The product is now called **PointVaccin**, the same in every language.
- Pages: `<title>`, header name and the "+" badge in `frontend/index.html` and `frontend/m.html`
  (phone upload); `.brand__mark` removed from `app.css`; the name is `translate="no"`.
  `ui.app_name` = "PointVaccin" in DE/EN/FR/IT (bundle rebuilt, only these texts and the version
  changed). Calendar files: `PRODID:-//PointVaccin prototype//EN`.
- Backend: FastAPI title (`/api/docs`), package docstring, `pyproject.toml` description,
  `Dockerfile` comment.
- Docs: headings of `README.md` (with the GSK case title "The Trusted Vaccine Navigator" kept as
  the case name), `AGENTS.md`, `design.md`, `requirements.md`; titles of `docs/system-design.html`,
  `frontend-backend.html`, `rules-engine.html`, `tests.html`; `docs/memory/legal-regime-2027.md`.
- Presentation `output/pptx/vaccine-navigator-presentation-template.pptx` (Sabrina's): the name
  on the slides and in the file properties, and the five red "+" badge shapes removed. The file
  name is kept so her next upload replaces it.
- Not changed: the Python package `navigator` (internal, never shown) and `Description.html`
  (the saved GSK case page). The A4 handout and the paper questionnaire never carried the app
  name or a badge: the handout's sender is the pharmacy (design.md §6).
- **Logo:** added later the same day, see the entry above.

**Checked.** `pytest`: 177 passed. Browser: header "PointVaccin" without a badge, tab title
"PointVaccin" in EN and DE, phone page the same. Presentation rendered with Quick Look: title
slide "PointVaccin", no badge.

---

## 2026-12-05 · Booklet step: language picker in the header, no recommendations before the questions

**Reported by:** Marek.

**Problem.** The interface language was hidden in Settings. The booklet review showed a status
next to each vaccine ("Booster due", "Up to date"), so the page made a recommendation before the
follow-up questions had been answered.

**Fix.**
- `frontend/index.html`: the language select moved from Settings into the header, left of
  "Paper questionnaire" (same `id="lang"`, so `app.js` is unchanged; label visually hidden,
  `translate="no"`). `.top-bar__tools` wraps on narrow screens.
- `renderReview()` in `app.js`: no status mark on the vaccine headings (`STATUS_TONE` and the
  "No status" mark removed); entries are sorted by date (`doseSortKey()`). Statuses and
  recommendations appear only on the results page, after the follow-up questions.
- Docs: `requirements.md` (status shown with the results), `design.md` §5 step 4 and §6,
  `docs/counter-visit.html` (review mock without statuses), `docs/frontend-refinement.md`
  (booklet status colours superseded).

**Checked.** Browser, demo B3: header shows the language picker next to "Paper questionnaire" at
1280 px and wraps at the pane width; switching to Deutsch translates the page; the review page
has no status mark; Continue still shows the follow-ups and results.

---

## 2026-12-05 · Booklet reader: month words, swapped day and month, several dates in one box, dose numbers

**Reported by:** Marek: "the case can always look differently".

**Problem.** The normaliser only knew digit dates (`3.4.15`, `1977`, `06.2013`). A month written
as a word ("3. April 2015", "1er avril 15") or as a Roman numeral ("3.IV.2015") became
"Date not readable" and had to be typed in. A date with day and month swapped ("4.15.2016") was
dropped. A box holding a whole series ("12.3.15 / 14.4.15 / 20.10.15") was one unreadable row. And
the review only showed a dose number when the booklet wrote one, so a TBE series without
"1/3" markings showed three unnumbered rows.

**Fix.**
- `booklet/normalise.py` `parse_date()`: month words in DE/FR/IT/EN with short forms
  (`MONTH_WORDS`), Roman months, year-first dates, ordinals ("1er", "1°"). Day and month are
  swapped only when the date as written cannot exist and the swapped one can (`_day_month_year`);
  the dose gets `day-month-swapped`, an uncertain flag, so the pharmacist confirms it. A date
  neither way can be read stays unreadable.
- `split_dates()` + `normalise_page()`: a box with several full dates becomes one dose per date
  (`several-dates-in-box`), ids `p1-3.1`, `p1-3.2`, ...
- `dose_marking()` (replaces the body of `dose_number()`): "1/3" (number and series length),
  "2. Dosis", "1re dose", "dose 2", "2ª dose", "zweite Dosis", "seconda dose"; "Booster", "Rappel",
  "Auffrischung", "richiamo" → booster, also when written in the product field ("rappel
  Tétanos"). New display-only `Dose` fields `dose_of` and `booster` (`engine/models.py`).
- New `booklet/series.py` `series_labels()`, returned as `series` by `/api/evaluate`: each dose's
  place in its series, display only (the engine counts doses itself and never reads it). Rules,
  decided by Marek with the sources: a number or booster written in the booklet wins and the
  count continues from it; otherwise doses are numbered in date order up to the documented series
  length (TBE 3, D01 p.22; shingles subunit 2, D01 p.15 / D02 p.19; MenB 2, D01 p.14 / D02 p.13;
  dT basic immunisation 3, D01 p.15) and later doses are boosters. A larger gap than the schedule
  does not restart the count, because D01 p.21 says an interrupted series is not restarted: the
  dose is numbered on and, for TBE (window 0–12 months), marked "late". dT doses count as the
  basic series only when 12 months or less apart, so lone adult boosters get no guessed number
  (Claude's choice: the 12-month window is not in the sources). Flu, COVID-19, pneumococci, RSV
  and live zoster are not numbered unless the booklet says so.
- Review row (`doseLabel()` in `app.js`): "dose 2 of 3", "booster", "(from the dates)" when
  inferred, "later than the schedule, the series continues" when late.
- Reader prompt (`booklet/reader.py`): copy month words and Roman numerals as written, keep the
  written order of day and month, one entry per date when a box holds several.
- New texts `ui.dose_of`, `ui.booster`, `ui.dose_from_dates`, `ui.dose_late`,
  `flag.day-month-swapped`, `flag.several-dates-in-box` in DE/EN/FR/IT; bundle rebuilt.
- Docs: `design.md` §5 steps 2–4.

**Checked.** New `tests/test_series.py` (33 tests): month words, Roman and ISO dates, the swap
rule (swapped only when nothing else fits), box splitting, dose markings, TBE series then
booster, interrupted TBE marked late, written number wins, written booster completes the series,
lone dT doses unnumbered, flu and live zoster unnumbered, demo B3, `/api/evaluate` returns
`series`. `pytest`: 177 passed. Browser, demo B3: TBE "dose 1 of 3 (from the dates)" to "dose 3 of
3", then "booster" (written in the booklet); shingles "dose 1 of 2", "dose 2 of 2"; in German
"Dosis 1 von 3 (aus den Daten)". Not checked with a live read of a real photo: the prompt change
only takes effect on the next paid read.

---

## 2026-12-05 · Post-exposure reason read as a ban; it is an insurance rule plus a risk assessment

**Reported by:** Marek, on a TBE result answered "yes" to injury or exposure: "isn't it that a
pharmacist could also give it after exposure … but just that the insurance wouldn't pay?"

**Problem.** The WHY column said "Vaccination after an exposure needs a medical order." That
reads as if a pharmacist may not vaccinate at all. The source says something narrower.

**Why.** The text left out half of the source. D03 (BAG commentary on the KLV changes, p.3–4)
lists post-exposure vaccination under "In bestimmten Situationen übernimmt die OKP die Kosten …
nur auf ärztliche Anordnung", so the medical order is what makes basic insurance pay. Whether a
pharmacist may vaccinate is cantonal (HMG Art. 24 Abs. 3); the pharmaSuisse table allows TBE in
ZH, and its only exposure footnote ("Nur die präexpositionelle Impfung ist erlaubt") is on
rabies. But the same D03 paragraph also says "Vorgängig sind eine medizinische Risikoabschätzung
und gegebenenfalls weitere Massnahmen nötig", so a medical risk assessment comes first.

**Fix.** Text only, decided by Marek: the verdict stays "Doctor needed" (team rule in
`requirements.md`, "Medical order needed for OKP … → doctor needed"). Message `gate.post_exposure`
in `knowledge/messages/{de,en,fr,it}.json` now says both halves, e.g. EN "After an exposure, a
medical risk assessment comes first; basic insurance pays only with a medical order." Bundle
rebuilt (version `2027.1-ea1181819979`); the bundle diff is these four texts and the version
only. Not changed: the same wording issue in `gate.pregnant` and `gate.immunodeficient` (also
D03 "OKP … nur auf ärztliche Anordnung"); open for the team.

**Checked.** `pytest`: 144 passed. In the browser: TBE with exposure "yes" shows the new reason in
the WHY column and in "Speak to a doctor because".

---

## 2026-12-05 · Server froze while a booklet page was being read

**Reported by:** found while changing the reader's limits (entry below); Giulio asked for the fix.

**Problem.** While one page was being read, the whole server stood still: pages meant to be read
in parallel were read one after another, and the phone upload, polling and every other screen
waited until the read ended.

**Why.** `api_read_booklet()` and `api_read_intake()` in `api.py` are `async` endpoints but called
the blocking `read_page()` / `read_intake()` directly. That blocks the event loop, and the server
runs one worker (phone upload sessions live in its memory), so nothing else could run.

**Fix.** `api.py`: both endpoints now call the reader through `run_in_threadpool` (Starlette), so
the read runs in a thread and the event loop stays free. `design.md` §2 item 4 says so.

**Checked.** Against the app in memory (httpx ASGI transport) with a reader stub that sleeps 1 s:
three reads plus `/api/health` sent together. Before: the reads finished one after another at
3.0 s and the health check waited until 3.0 s. After: all three reads at 1.0 s, health at 0.1 s.
Full pytest suite.

---

## 2026-12-05 · Booklet reader: streamed call, 64000 tokens, 120 s limit per page

**Reported by:** Giulio asked whether `max_tokens` 16000 was enough for the reader and agreed
to this change.

**Problem.** A busy double page could fail although it was readable. Two limits were too tight
for a high-effort read: 16000 tokens for thinking and answer together, and a 180 s client
timeout. A long read failed with "the page had too much to read at once", or with "the reader
could not be reached", which wrongly points at the network.

**Why.** `ask_claude()` sent one non-streamed request. Thinking cannot be turned off on Claude
Opus 5.5 and counts against `max_tokens`. Without streaming, nothing arrives until the answer is
complete, so the 180 s timeout capped the whole generation.

**Fix.** `booklet/reader.py`: `ask_claude()` now streams (`client.beta.messages.stream`, in the
new `_stream_reply()`) with `MAX_TOKENS` 64000 and `TIME_LIMIT` 120 s for the whole read, then
"the reader took too long, enter the answers by hand" and manual entry. The read runs in a small
thread pool so the limit holds even when the stream is silent; when the limit passes, the stream
stops at its next event and closes the connection. Each read logs its output tokens, time and
stop reason (no content), so the cap can be checked against real pages. `intake.py` shares
`ask_claude()` and gets the same behaviour. Docs: `design.md` §5 step 2 and §8, `docs/tests.html`.

**Checked.** A fake streaming client (no API calls) for: a normal read (returns the page; stream
closed), a slow read (ReaderUnavailable after exactly the limit; the worker stopped at the next
event and closed the stream), `max_tokens` and `refusal` stops (the existing messages). Full
pytest suite. Not yet run against the live API: read time and token use on B1–B5 are still unmeasured.

---

## 2026-12-05 · Rules engine: TBE dose 3 after a late dose 2, year-only dates across a band birthday, uncertain entries beyond four

**Reported by:** Giulio asked for a review of the rules engine (`docs/rules-engine.html`, weak
points W1–W3) and for these three to be fixed. Each was reproduced with `evaluate()`.

**Problem.**
- W1: TBE doses on 10.01 and 10.06.2026 gave dose 3 "give here" from 10.07.2026, one month after dose 2.
- W2: born 15.06.1940, three old dT doses plus one written "2005", reference date 01.03.2025:
  "give here" with no question, although a dose in May 2005 (age 64) means up to date until May 2025.
- W3: with five uncertain dT entries, the decisive one ("2012") listed first in the booklet got no
  question and no warning; alone, it is asked.

**Why.**
- W1: with 2 doses, `vaccines.tbe()` counted dose 3 from dose 1 only (`add_months(first, 6)`).
- W2: `pipeline.date_options()` tried a partial date only on its first and last day. The dT
  interval jumps at 65 (+20 years before, +10 after), so both ends can agree while a mid-year
  date does not.
- W3: `evaluate_case()` combined `[-4:]`, the last four uncertain entries in booklet order; the
  rest silently took their earliest reading.

**Fix.**
- `vaccines.tbe()`: dose 3 from the later of dose 1 + 6 months and dose 2 + 5 months (the gap the
  D01 p.22 timetable leaves); the calculation shows both. Merged with Marek's 6–12 month window
  from the same day: the window ends 12 months after dose 1, and when a late dose 2 pushes the
  start past that, the next dose is a single date. The licences (interval 2→3 "gemäss
  Zulassung") are not among our sources: open question in design.md §12.
- `pipeline.date_options()`: a partial date also tries the day before and the day of any
  birthday inside it at an age in `AGE_AT_DOSE_BANDS` (11, 16, 25, 65).
- `pipeline.evaluate_case()`: the readings of the `MAX_VARIED` (4) entries whose latest reading is
  most recent are combined; every older uncertain entry is tried alone and asked if it changes
  the result, else it gets the `entry.no_effect` warning. No new message codes, no bundle rebuild.

**Checked.** New tests in `test_rules.py` (`test_tbe_dose_3_waits_for_late_dose_2`,
`test_year_only_dose_is_tried_on_both_sides_of_the_65th_birthday`,
`test_year_only_dose_inside_one_age_band_keeps_two_readings`,
`test_age_at_dose_thresholds_are_all_band_birthdays`,
`test_fifth_uncertain_entry_is_not_fixed_silently`) fail on the old code and pass; full suite
144 passed after rebasing onto Marek's dose plan.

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
