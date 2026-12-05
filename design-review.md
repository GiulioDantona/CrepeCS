# Review of the system design (design.md)

Reviewed 05.12.2026 against [requirements.md](requirements.md), the data pack (all 5 booklets, the cantonal table, the official PDFs) and the Claude API documentation.

**Status (05.12.2026):** fixes for F1–F6 are now in `design.md`. Where a fix depends on an open decision (dT before 16, reported doses, what counts as a follow-up dose), design.md applies the proposed answer and marks it as open in its §12. F7–F13, the minor items and the decisions in §7 are still open.

## 1. Verdict

**The architecture is sound. A few details of the data model would give wrong answers on the data pack's own booklets, so fix them before writing rules.**

The main choices are right for this case and match what the judges score:
- the decision comes from a deterministic engine,
- the model only reads booklets,
- every rule carries a checked quote,
- the engine returns codes and a renderer writes DE/FR,
- nothing is stored,
- follow-up questions come from probing.

Keep all of these.

The problems are in the detail of the data model, and most of them show up on the booklets themselves:

- the verdict rule sends people to the doctor for vaccines they don't need;
- the model has no "not yet" state;
- the model has no year-only date;
- the model doesn't record whether a dose is documented or only reported by the patient;
- the model has no idea of a "first dose".

The quote check, as specified, rejects the very dT passage the design cites as its example.

Scope is the other risk. The hackathon runs 4–6 December, so about one working day is left, and the plan carries a lot of infrastructure (CI, OpenAPI type generation, a compile pipeline, 4 languages). Section 6 lists what to cut.

## 2. What is sound (keep)

| Choice | Why it holds up |
|---|---|
| Deterministic engine, model only for reading booklets | Exactly what "Safety & feasibility (30%)" asks for; makes "same answer in DE and FR" automatic. |
| Engine returns codes, renderer writes text | Language parity by construction; testable without any text. |
| Citations with exact quotes, verified at build time | Directly targets "Accuracy & sourcing (40%)". The check must be fixed (see F7). |
| Three-valued facts (yes / no / unknown) | The right base for "I don't know". |
| Probing for follow-up questions | Simple, generic, needs no per-question code. Sound as a heuristic, needs a safety net (F8). |
| Stateless backend, whole case on every request | Matches the privacy rules, no session bugs, easy to test. |
| Booklet schema with no fields for names or stamps | Good privacy-by-design story for the pitch. |
| Uncertain entry asked only if it changes the answer | Proven useful by B1 (TBE date "19/1.16": both readings give "booster due", so no question is needed). |
| Cantonal table as generated data | Verified: the Rules sheet has exactly 208 unique `canton|vaccine` keys. |

## 3. Findings

Severity: **Blocking** = gives a wrong answer on the data pack or cannot represent it; **Important** = wrong answers in plausible cases, or a check that will not work; **Minor** = worth doing if time allows.

### Blocking

**F1. The verdict rule sends people to the doctor for vaccines they don't need.**
§4 says verdict = "worst of gates, status and canton: doctor > I don't know > postpone > give here > nothing due". A gate or a canton "not in list" then beats "nothing due":
- B1 with fever → dT shows "postpone", although dT is up to date until 22.05.2037.
- B2 (NE, 67) with no RSV risk factor → RSV is not recommended, but NE does not list RSV, so the worst-of rule shows "doctor needed".
- Any pregnant patient → "doctor" on every row, including up-to-date ones.

*Fix:* decide in two steps. First, is a dose due now? If not, the verdict is "nothing due" (or "not yet", F2), with the permission shown only as information. Only when a dose is due, take the worst of gates and canton.

**F2. There is no "not yet" status or verdict.**
B2 had Shingrix dose 1 on 15.10.2026, so dose 2 is due from 15.12.2026. On the reference date (05.12.2026) the honest answer is "series in progress, come back from 15.12.2026". The status enum has no value for this: "up-to-date" is misleading and "catch-up" means now. The verdict enum has none either: "postpone" means fever. The same applies to COVID within 6 months of the last dose.

*Fix:* add status `series-in-progress` (or `next-dose-scheduled`) and verdict `not-yet`, using `NextDose.from`.

**F3. Year-only dates cannot be represented.**
Three booklets have them: B2 "1977 rappel Tétanos", B3 "1968 Tetanus", B4 "1996 dT". `ExactDate | DateCandidates | UnknownDate` cannot hold "some day in 1996".

*Fix:* add `PartialDate(year, month?)` with earliest and latest dates. The engine computes the next dose as an interval. The result is definite when the whole interval falls on one side of the reference date; otherwise probing asks.

**F4. Documented and patient-reported doses are not told apart.**
- B3: "1968 Tetanus lt. Pat." ("laut Patient", reported by the patient, no stamp).
- B2: "1977 rappel Tétanos (recopié)" (copied from an older record).

D01 says that when earlier dT doses were "wahrscheinlich durchgeführt … aber nicht dokumentiert", you give a dose and check antibodies, or treat the person as unvaccinated. Counted as normal doses, they make B3's basic immunisation look complete (3 entries) when only 2 are documented. That would turn a "doctor / ask" case into "up to date".

*Fix:* add `provenance: documented | patient-reported | transcribed` to `Dose`, and a coded rule (with its quote) on whether each kind counts.

**F5. dT when the last dose was given before age 16: listed as an open question, but it is booklet B5.**
B5 (born 30.09.2007) had her last dTpa on 04.06.2019, at 11. The bands in the YAML start at 16, so B5's dT cannot be computed and its golden case cannot be written. The natural reading of D01 p.14 is "booster at 25" (next due 30.09.2032).

*Fix:* decide today, cite D01 p.14, add a band `age_to: 15 → at_age: 25`.

Also: D01 says that when diphtheria and tetanus doses differ, the tetanus doses count ("werden die Tetanusdosen … berücksichtigt"). So T-only entries ("Tetanus", "rappel Tétanos") must count. `counts_doses_with: [d, T]` should mean "contains T", and that needs a test.

**F6. "Follow-up doses only" needs the idea of a first dose, and the pipeline does not have it.**
The canton table has 5 such rows: GR (dT, pneumococcal, meningococcal) and VD (shingles, dT). B5 is in VD. The engine must know whether the dose to give would be the person's first dose of that vaccine.

*Fix:* first dose = no documented earlier dose with the vaccine's antigen. Then "follow-up only" + first dose → doctor. Test it on B5's dT booster: a follow-up dose, so allowed in VD.

### Important

**F7. The quote check will reject correct quotes.**
Tested on the real PDF: the design's own dT citation (D01 p.14, "…im Alter von 16–24 Jahren und von 20 Jahren im Alter von 25–64 Jahren") **fails** the specified "whitespace-normalised" match, because the extracted text reads "16– 24". The D01 text also contains 49 lines with soft hyphens, and the RSV bulletin a few more.

A normaliser that removes *all* whitespace and soft hyphens and applies Unicode NFKC finds the quote, and finds it on page 14 alone. Tables come out with their columns interleaved (D01's dT interval table extracts as "dT in 10 Jahren falls Auffrisch dT in 20 Jahren falls …"), so quotes from tables will never match.

*Fix:*
- normalise as above;
- check the quote on the cited page only (`pdftotext -f p -l p`), not anywhere in the document;
- for table cells, allow `verified: manual` together with the name of the person who checked it.

**F8. Probing needs a safety net and a "pending" state.**
Testing one fact at a time is a greedy heuristic. If two unanswered facts only matter together, neither flip changes the result, so nothing is asked and the result stays "I don't know" for ever. Two more gaps:
- **`needed_facts` drifts from the code.** A hand-declared list will drift from the code. Take it from the trace instead: the facts the evaluation actually read (the trace already records "inputs used").
- **No pending state.** Before the follow-ups are answered, results show `dont-know`, which is a *final* answer with "where to check". Add a `pending` state, so the live screen never flashes "I don't know" for a question it is about to ask.

*Safety net:* if a result is undecided because of facts not yet asked, and probing proposes nothing, ask those facts directly.

**F9. The booklet design calls a normal entry uncertain.**
COVID doses are written in the influenza section in B2 (Spikevax) and in B3 (Comirnaty LP.8.1). That is common practice. The rule "section header disagrees with the brand → uncertain" would flag correct entries in 2 of 5 booklets.

*Fix:* the brand mapping wins. The section header is a fallback only for unknown products; a mismatch is a note, not uncertainty.

Generalise uncertainty from "candidate dates" to "candidate readings", so a doubt about *which vaccine* an entry is can also be probed.

**F10. The date normaliser misses the booklets' real formats, and one strong check is missing.**
The design handles two-digit years. The booklets also have:
- one-digit years ("3.4/5"),
- slashes ("19/1.16"),
- year-only dates (F3),
- dose marks ("1/2", "1re dose", "Booster", "Auffrischung").

Add a shelf-life check: the vaccination date must fall between `EXP − ~3 years` and `EXP`. That check settles B1's "3.4/5" (sticker EXP 08.2016 → 2015, not 2005); the design only checks "expiry before vaccination date".

Also, the normaliser needs the date of birth, but photos are sent as soon as they are attached, possibly before the DOB is typed. Return every century candidate from `/api/read-booklet` and filter them with the DOB in `/api/evaluate`.

**F11. "Healthy persons only" cantons are the common case, not an edge case.**
18 of 26 cantons limit pharmacy vaccination to healthy persons or persons "without particular risk": AG, AI, BE, FR, GL, GR, JU, LU, NE, NW, OW, SH, SO, SZ, UR, VD, VS, ZG. Four of the five booklets (NE, BE, VS, VD) are in such cantons.

The design adds only a warning, so a person recommended a vaccine *because of* a chronic disease gets "give here" where the canton may forbid it. The wording differs, and the difference matters:
- "healthy persons" (AG, BE, NE, SZ, UR, ZG…);
- "without particular *vaccination* risk" (GL, GR, LU);
- "without particular risk of side effects" (VS).

*Fix:* code one `general_condition` value per canton from the Cantons sheet, with a quote. Under "healthy only" with a risk-based indication → `dont-know` (or `doctor`) until the mentors say otherwise, in line with "a wrong answer is worse than no answer".

**F12. A vaccine requested but not recommended has no path.**
D01 says influenza vaccination "kann auch für alle Personen in Betracht gezogen werden, die ihr Risiko … vermindern möchten". A 30-year-old asking for a flu shot should get "can be given on request, not reimbursed", not "nothing due".

*Fix:* add the verdict `on-request` for requested vaccines whose only indication is the wish of the person, where the canton allows it.

**F13. The rule types will not cover pneumococcal, meningococcal and pertussis without turning YAML into a programming language.**
- Pneumococcal depends on valency history (PCV13/15 vs higher-valent vs PPV23 only; B3 has only PPV23).
- Meningococcal is two vaccines in one row (ACWY and MenB; B5 has both, MenB 1 of 2).
- dTpa adds the pertussis indication (infant contact, no pertussis dose in 10 years, minimum 2 years after the last tetanus dose).
- COVID needs "last dose *or infection* + 6 months, season start".

Under deadline, a hand-rolled condition language is where bugs hide.

*Recommendation:* keep the **tables** as data (intervals, age bands, brands, cantons, OKP lists, messages). Write each vaccine's **logic** as a small pure Python function whose rules are decorated with their citation ids (for example `@rule("dtp.interval", cites=["D01-p14-dt-boosters"])`), so each firing is recorded in the trace. It is as traceable as YAML for the pitch, faster to write and easier to debug. This trades away part of principle 1 ("rules are data"); say so in design.md if you take it.

### Minor

- **Cantonal row statuses.** The Rules sheet has 6 status values. The design maps two ("pharmaSuisse only", "older cantonal text"). Also map "(pharmaSuisse; cantonal text is general)" (AR, TG and UR RSV: treated as not allowed) and "cantonal text prevails over pharmaSuisse" (NE). TG's "with departmental permit" needs a warning.
- **NE shingles "only persons over 65".** Decide whether that means ≥65 or >65, cite it, and test the boundary day. Also define 29 February birthdays and 29 February + N years.
- **`/api/explainer` takes `results` from the browser.** Post the case and re-evaluate on the server instead: one source of truth, and the explainer always matches `knowledge_version`.
- **Golden tests inside the compile step.** The design makes the compile step fail when a golden test changes. Keep golden tests in pytest only, so a rule fix can still be compiled to see the diff.
- **Personal-data page.** The model still *sees* page 1 (name, address, DOB, allergies) even though the schema returns none of it. That is fine with fictional data; for production, say in the pitch that personal-data pages would be skipped or masked before upload.
- **Speed.** Probing runs about 2 × (open facts + uncertain entries) full evaluations. That is fine for < 50 ms if the engine uses plain dataclasses internally and does not re-validate pydantic models on every probe. Measure it.

## 4. Check of the language-model part (against the Claude API docs)

| Claim in design.md | Status |
|---|---|
| `claude-opus-5-5` through the Anthropic Python SDK | Correct model id. |
| Structured output with `output_config.format` + JSON schema | Correct. In Python, `client.messages.parse()` with a pydantic model validates the reply for you. |
| "Effort is set low" | Valid: `output_config={"effort": "low"}`. On Opus 5.5 thinking cannot be switched off (`{"type": "disabled"}` returns 400) and the default effort is `medium`, so set it explicitly. Measure low vs medium on B1–B5: faded entries (B4 "Dukor..") may need medium. |
| Downscale to ~2000 px long edge | Fine: current Opus models accept up to 2576 px on the long edge. The data pack photos are 1920 × 1404, so this is a no-op for them; for phone photos, 2576 px keeps more detail in handwritten digits. |
| Fallback to manual entry on timeout or refusal | Good. Check `stop_reason == "refusal"` before reading the content. The server-side `fallbacks` option exists if a retry on another model is wanted. |
| ≤ 15 s per page, pages in parallel | Plausible, not verified. Measure on B1–B5 today, at low and medium effort. |

## 5. How to test correctness

The judges weigh accuracy at 40%, so tests are worth more than features. In order of value:

### 5.1 Golden cases, written independently
The person who writes the expected results must not be the person who codes the rules, and must work from the PDFs, never from the engine's output (a snapshot of the engine tests nothing). For each booklet and each vaccine, write down: status, next dose date, permission, OKP, verdict, and the citation ids expected to fire.

Starting table, from reading the booklets (**draft: to be checked against D01/D02/D05 by the second person**):

| Booklet | dT | TBE | Other traps the booklet tests |
|---|---|---|---|
| **B1** Meier, 34, ZH | Last Boostrix 22.05.2017 at 25 → +20 → **22.05.2037, up to date** (Show calculation) | 3 doses 2015–16; last "19/1.16" = 19.01 or 19.11.2016 → **booster due either way** (warning, no question) | "3.4/5": one-digit year, settled by sticker EXP 08.2016. COVID in "Andere Impfungen". Flu, COVID, pneumococcal and RSV depend on the risk checklist. |
| **B2** Rochat, 67, NE | Last Td-pur 07.09.2004 at 45 → +20 → **due since 07.09.2024**. Basic immunisation not documented ("1977 … recopié", year only) → question | No entries → recommended (not TI) → start series | Shingrix 1/2 on 15.10.2026 → **dose 2 from 15.12.2026 (F2)**. Spikevax in the flu section (F9). Pneumococcal due, NE not in list → doctor. RSV only with high risk; NE not in list (F1). NE shingles min. age 65. |
| **B3** Zbinden, 78, BE | Last Revaxis 16.03.2010 at 61 → +20 → 16.03.2030 (D01: dose before 65 → 20 years). But "1968 lt. Pat." is patient-reported → only 2 documented doses (F4) | Last 20.05.2008 → **due since 20.05.2018** | PPV23 only (2013) → one PCV due. Shingrix 2/2 → up to date. RSV ≥75 → recommended, BE allowed, not reimbursed. COVID in the flu section. BE "healthy persons" (F11). |
| **B4** Furrer, 45, VS | Last Boostrix Polio 14.09.2006 at 25 → +20 → **due since 14.09.2026**. "1996 dT" year only (F3) | Encepur 04/2020 and 05/2020 → **3rd dose missing, continue series** (D01: no restart) | Mencevax ACWY "(Reise)": travel indication. "?.06.2013 Dukor.. 2x" faded: bonus vaccine, must be a warning, never a question. |
| **B5** Morand, 19, VD | Last Boostrix 04.06.2019 **at 11** → no rule yet (F5); likely next at 25 = 30.09.2032. VD dT "follow-up doses only" (F6) | No entries → recommended → start series | Bexsero MenB 1/2 on 12.09.2026 → dose 2 due; VD meningococcal not in list → doctor; OKP 16–19 catch-up. HPV, hepatitis B, MMR: bonus. |

Add the ~20 edge cases from design §9, plus one for every finding above (F1–F12): each finding becomes a test that fails today.

### 5.2 Property tests (Hypothesis)
Generate random cases (DOB, canton, history, facts) and check invariants instead of single answers:
- **Under 16:** every verdict is `doctor`.
- **Nothing due → no referral:** if no dose is due, the verdict is never `doctor`, `postpone` or `dont-know` (catches F1).
- **Unknown is consistent:** if a fact = yes and the same fact = no give the same result, then fact = unknown gives that result too.
- **Probing is sound:** flipping any fact that was *not* asked never changes the result.
- **Probing converges:** answering the asked questions with random yes/no leaves no `pending` result after a few rounds (catches F8).
- **Order independence:** shuffling the history or duplicating an entry changes nothing.
- **More history never hurts:** adding a later valid dose never makes a status worse or a next date earlier.
- **Sources everywhere:** every result has at least one citation, and every cited id exists.
- **Language independence:** every reason code renders in DE and FR with all its parameters filled.

### 5.3 Data integrity
- Re-read `Cantonal_table.xlsx` with a second, independent reader and compare all 208 rows with the compiled bundle.
- Check the bundle against the Overview sheet's own totals. Allowed per vaccine: 26, 26, 26, 22, 23, 19, 18, 11. Follow-up only: 0, 0, 0, 1, 2, 1, 1, 0. Not in list: 0, 0, 0, 3, 1, 6, 7, 15.
- Check every quote on its cited page with the normaliser from F7.
- Have a second person confirm, quote by quote, that each quote actually supports its rule. The script can only check that the text exists.

### 5.4 Booklet reader evaluation
- Hand-label every row of B1–B5 (date as written, resolved date, product, vaccine, dose number, legibility).
- Score each field. The metric that counts is **confidently wrong**: an entry marked `clear` that is wrong. It must be 0.
- Run each page 5 times: the model is not deterministic, so measure the spread, not one lucky run.
- Score end to end: the per-vaccine status from the model's reading vs from the hand labels. A wrong digit that changes nothing matters less than one that flips a status.
- B1–B5 also tune the prompt, so make 2–3 held-out test pages (photos of team-written fake pages, rotated, with glare) to detect over-fitting. Add a blank page and a non-booklet photo: both must return zero entries.

### 5.5 End to end, privacy, neutrality
- One browser test runs B3 (the richest booklet) through the whole flow and checks it finishes in under 30 s.
- A logging test checks that no request body content reaches the logs. A browser check confirms nothing is written to localStorage.
- A test renders every reason code and the patient explainer and checks that no brand name from `brands.yaml` appears.

## 6. Scope for the remaining time

Judging weights: accuracy & sourcing 40%, safety 30%, usability 20%, creativity 10%. Spend time in that order.

**Keep (critical path):**
1. Golden expectations for B1–B5 first (§5.1). They define exactly which rules the demo needs.
2. Engine with F1–F6 fixed, dT and TBE with Show calculation, then the other six.
3. Citations with the fixed check (F7).
4. Booklet reader + review list (F9, F10).
5. One live follow-up screen.
6. DE and FR, explainer, print.

**Cut or defer:**
- CI: run pytest locally.
- OpenAPI → TypeScript type generation: hand-write the few types, or use server-rendered pages if the frontend people are short.
- EN/IT and .ics: last.
- One container: run backend and Vite dev server side by side for the demo.

## 7. Decisions to take today (team or GSK mentors)

1. dT when the last dose was given before 16 (B5): next at age 25?
2. Do patient-reported or transcribed doses count toward basic immunisation (B2, B3)?
3. "Healthy persons only" cantons: what happens when the indication is a chronic disease?
4. "Follow-up doses only": is a booster a follow-up dose? Is the first-ever dose of a vaccine the only one that needs a doctor?
5. A vaccine requested but not recommended (flu on request): show "on request, not reimbursed"?
6. Tetanus after injury, D02 p.4 vs D03 p.4: already in conflicts.yaml; confirm the answer is `dont-know`.
7. Start of the flu/COVID season: 1 September proposed. Every booklet works with any reasonable date, but the rule needs one.

## 8. What was checked

- `design.md` and `requirements.md` read in full.
- All 12 booklet photos (B1–B5) read entry by entry.
- `Cantonal_table.xlsx` (all 5 sheets) and `Sources_metadata.xlsx` parsed.
- The official PDFs extracted with `pdftotext`. The dT passages of D01 p.14–15 were read, and the quote check was tested against the real text.
- The model, structured-output, effort and image-size claims checked against the current Claude API documentation.
