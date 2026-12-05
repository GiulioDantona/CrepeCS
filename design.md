# The Trusted Vaccine Navigator – System design

Proposed 05.12.2026; stack decided the same day: **Python backend**. Revised 05.12.2026 with fixes F1–F6 from the [design review](design-review.md) (verdict in two steps, "not yet", partial dates, dose provenance, dT before 16, first dose). Builds on [requirements.md](requirements.md). Explainer pages: [system design](https://claude.ai/artifact/M3tik5HYm17wYxXPdxwCx1) (`docs/system-design.html`) and [one counter visit](https://claude.ai/artifact/4M7HZthP2FUWkQVfLE6Seg) (`docs/counter-visit.html`).

## In one paragraph

Every decision comes from a **deterministic rules engine** that reads a **versioned knowledge bundle**. The team writes the bundle by hand from the data pack, and every rule carries an exact quote. The engine is a pure Python package behind a **stateless FastAPI backend**: the browser posts the case, gets results and the remaining questions back, and posts again on every follow-up click. Nothing is stored on either side. A language model is used in one place only: reading booklet photos into a verbatim list, which the pharmacist checks. Explanations come from templates in DE, FR, EN and IT, rendered by the backend after the decision, so the decision is the same in every language.

## 1. Design principles

1. **Rules are data.** Each vaccine is a YAML file built from a small set of rule types (age band, risk-condition list, interval from last dose, seasonal dose, single dose, series). Code holds the rule types; data holds the vaccines.
2. **Language models stay at the edges.** One reads booklets: verbatim text and dates, marked uncertain where unsure, never statuses. The engine computes every status, date, permission and insurance result.
3. **Three-valued facts.** Every health fact is `yes`, `no`, `unknown`, or not asked yet. Rules carry `unknown` through instead of guessing. Pharmacist answered "unknown" and the fact decides → "I don't know" or "doctor needed".
4. **Every output carries its sources.** Each fired rule records its rule id, citation ids and the inputs it used. "Why", "Sources" and "Show calculation" are all built from this trace.
5. **Stateless.** No database, no patient storage, no request-body logs. The visit lives in browser memory; each request carries the whole case. PDFs and calendar files are made in the browser.
6. **Codes, not sentences.** The engine has no language input. It returns reason codes and parameters; a separate renderer turns them into text afterwards.

## 2. Architecture

Data flow (the diagram is in `docs/system-design.html`):

1. **Build time.** The team reads the data pack and writes rules with exact quotes (YAML). A compile step adds the spreadsheet tables, verifies everything and produces `knowledge.bundle.json`, which the backend loads at start.
2. **Browser.** Screens only. Booklet photos go to the backend as soon as they are attached; the reviewed doses, the first form and the follow-up answers make up the case, which is posted to the backend on submit and again on every follow-up click. The browser makes the PDF (print stylesheet) and the .ics file.
3. **Backend (Python, stateless).** The rules engine evaluates the case; the renderer turns its codes into text in the interface language; the booklet reader calls the vision model and normalises what comes back. Each request is handled in memory and forgotten.
4. **Vision model.** Page images are the only data that leave our own system.

| Component | Job | Runs | Built with |
|---|---|---|---|
| Knowledge bundle | All rules, tables, citations, translations, with a version and hash | Loaded by the backend at start | YAML + generated JSON, validated with pydantic |
| Rules engine | Case → results + decisive questions + trace | Backend, as a pure package (no web or I/O imports) | Python 3.12, pydantic v2, dateutil |
| Text renderer | Reason codes → sentences in DE/FR/EN/IT, patient explainer | Backend, after the engine | Python, message catalogs |
| Booklet reader | One page image → model → normalised, flagged doses | Backend | Anthropic Python SDK + pure-Python normaliser |
| API | `/api/evaluate`, `/api/read-booklet`, `/api/explainer`, `/api/meta` | Backend | FastAPI, uvicorn |
| Pharmacist UI | First form, booklet review, follow-ups, results, settings, print, .ics | Browser | React + Vite + TypeScript; types generated from the OpenAPI schema; look and patterns per §6.1 (Swiss design system + NHS service manual) |

**Why a stateless Python backend:** rules, citations, renderer and the model's API key live in one place, the engine matches requirements 1.3, and the team can write and test rules in one language. Each request carries the whole case, so no session is kept: a follow-up click is one POST, well under 150 ms. The engine package has no FastAPI imports, so tests and scripts call it directly.

### API

```
POST /api/evaluate      { case, ui_lang }                → results (codes + rendered text), questions, knowledge_version
POST /api/read-booklet  one page image (multipart)       → raw entries + normalised doses with flags
POST /api/explainer     { results, patient_lang }        → patient text (sections, no personal data)
GET  /api/meta                                           → knowledge version and date, cantons, vaccines, question catalog
```

FastAPI serves the built frontend as static files, so the whole app is one container.

## 3. Knowledge bundle

```
knowledge/
  sources.yaml            generated from Sources_metadata.xlsx (D01–D05, T01: title, version, date, URL)
  citations.yaml          hand-written: id, doc, page, section, exact quote (original language)
  national-2027.yaml      min. age 16, medical-order cases, franchise rule (D02, D03, National_2027)
  vaccines/<id>.yaml      one per vaccine: names ×4, recommendation, schedule, OKP, gates, each rule with cite:[…]
  risk-conditions.yaml    the D01/D02/D05 checklist; per item: which vaccines it triggers, implies immunodeficiency?
  brands.yaml             brand / abbreviation → vaccine, antigens (d, T, pa, IPV…), PCV valency
  cantons.json            generated from Cantonal_table.xlsx › Rules: 26 × 8 = 208 rows
  canton-conditions.yaml  hand-coded flags from › Cantons: excludes pregnancy, immunodeficiency, autoimmune (AR, SG, ZH),
                          off-label (ZH), polio combinations (FR), "healthy persons only" (BE, GL, LU…), row status
  messages/{de,fr,en,it}.json   reason codes, statuses, questions, explainer templates
```

`python -m navigator.knowledge.compile` (openpyxl for the spreadsheets, PyYAML, pydantic validation) compiles all of it into `knowledge.bundle.json` and **fails the build** when:
- a quote in `citations.yaml` is not found in the text of its PDF (whitespace-normalised `pdftotext` output);
- a rule has no citation, or cites an unknown id;
- a canton × vaccine pair is missing or duplicated (must be exactly 208);
- a reason code has no message in DE or FR (EN and IT warn only);
- any golden test case changes its result.

Example rule file (shape, values to be checked against D01/D02):

```yaml
id: dtp
names: { de: Diphtherie-Tetanus(-Pertussis), fr: Diphtérie-tétanos(-coqueluche), en: Diphtheria-tetanus(-pertussis), it: Difterite-tetano(-pertosse) }
counts_doses_with: T                          # every dose containing tetanus counts: T alone, dT, dTpa, dTpa-IPV…
                                              # (D01 p.21: when d and T counts differ, the tetanus doses decide)
basic_immunisation:
  min_doses: 3
  counts_provenance: [documented]             # patient-reported / transcribed doses don't count until decided (§12)
  if_incomplete_or_unknown: doctor
  cite: [D03-p4-catch-up, D01-p21-undocumented-dt]
schedule:
  type: interval_by_age_at_last_dose
  bands:
    - {               age_to: 15, next_at_age: 25 }   # last dose before 16 (B5): proposed, to be confirmed (§12)
    - { age_from: 16, age_to: 24, add_years: 10 }
    - { age_from: 25, age_to: 64, add_years: 20 }
    - { age_from: 65,             add_years: 10 }
  cite: [D01-p14-dt-boosters, D01-p15-dt-from-65, D02-p4-dt]
canton_key: "Diphtheria-tetanus-pertussis booster (± polio)"
```

## 4. Rules engine

### Data contract

Pydantic models; the frontend's TypeScript types are generated from the OpenAPI schema, so both sides share one contract.

```python
Tri = Literal["yes", "no", "unknown"]                   # a missing key = not asked yet
VaccineId = Literal["influenza", "covid19", "tbe", "zoster", "dtp", "pneumo", "mening", "rsv"]

class PartialDate(BaseModel):                           # year only, or month and year: "1977", "1996"
    year: int
    month: int | None = None                            # earliest() / latest() give the interval it stands for

class Dose(BaseModel):
    vaccine: str                                        # a VaccineId, or a bonus vaccine
    antigens: list[Antigen]                             # d, T, pa, IPV…
    valency: Valency | None = None                      # PCV13/15/20/21, PPV23
    date: ExactDate | PartialDate | DateCandidates | UnknownDate
    dose_no: int | None = None
    provenance: Literal["documented", "patient-reported", "transcribed"] = "documented"
                                                        # "lt. Pat." → patient-reported; "recopié" → transcribed
    confirmed: bool
    product_as_read: str | None = None

class Case(BaseModel):
    dob: date
    canton: Canton
    reference_date: date                                # defaults to today
    history: list[Dose] | Literal["no-booklet"]
    facts: dict[FactId, Tri] = {}
    requested: list[VaccineId] = []

class VaccineResult(BaseModel):
    vaccine: VaccineId
    status: Literal["up-to-date", "booster-due", "catch-up", "series-in-progress",
                    "info-missing", "postpone", "not-recommended"]
                                                        # series-in-progress: next dose of a started series not due yet
    next_dose: NextDose | None                          # {date} | {now} | {from}
    dose_kind: Literal["first", "follow-up"] | None     # the dose that is due; first = no countable earlier dose
    permission: Literal["allowed", "follow-up-only", "doctor"]
    insurance: Literal["covered", "medical-order", "not-reimbursed", "unknown"]
    verdict: Literal["give-here", "doctor", "dont-know", "postpone", "not-yet", "nothing-due"]
    reasons: list[Reason]                               # code + params, no text
    fired: list[Firing]                                 # rule id, citation ids, inputs used
    calculation: Calculation | None = None              # last dose, rule, citations, result
    warnings: list[Reason] = []

def evaluate(case: Case, kb: Bundle) -> Evaluation: ...   # results, questions, knowledge_version
```

### Pipeline per vaccine

| Stage | Decides | Main sources |
|---|---|---|
| Gates | Under 16 → doctor at once, for every vaccine. Fever → postpone. Pregnancy, immunodeficiency, autoimmune (canton), contraindication, post-exposure → doctor. Apart from under 16, a gate only affects a vaccine with a dose due now (see Verdict) | D03 p.3–4, National_2027, Cantons sheet |
| Recommendation | Recommended for this person? (age, risk list, exposure, TBE area) | D01, D05 |
| Status | Up to date / booster due / catch-up / series in progress (next dose of a started series not due yet) / information missing. Short-circuits: if up to date, recommendation facts are not needed. Doses count by provenance as the vaccine file says (patient-reported and transcribed doses don't count toward basic immunisation for now). A partial date gives a definite status when its earliest and latest dates lead to the same answer; otherwise it is probed like an entry with candidate dates | D01 schedules, D01 p.21 |
| Next dose | Date from the coded interval, with a calculation trace; from a partial date, the earliest and latest result. Also whether the due dose is a **first dose** (no countable earlier dose with the vaccine's antigen) or a follow-up dose | D01 p.14–15, 22, 30, 15 |
| Canton | Allowed / follow-up doses only (a first dose → doctor; a follow-up dose → allowed) / not in list; min. age; general conditions; row-status warnings | Cantonal table |
| OKP 2027 | Covered / medical order needed / not reimbursed / unknown | D02, D03, D05 |
| Verdict | Two steps. **1. Is a dose due now?** Up to date or not recommended → `nothing-due`; series in progress, or next dose after the reference date → `not-yet` with the date. Gates and canton don't change these; permission and insurance are still shown, as information. **2. Only if a dose is due now:** worst of gates, status and canton: doctor > I don't know > postpone > give here. Under 16 overrides both steps (doctor). Insurance is shown beside the verdict and never blocks a dose the pharmacy may give | — |

Results are ordered: requested first, then "give here" now, then doctor needed, then not yet, then up to date, then not recommended.

### Follow-up questions: probing

After each evaluation the engine finds the questions worth asking:

```python
for fact in needed_facts(case):
    if fact not in case.facts:                          # not asked yet
        if key(evaluate(case.with_fact(fact, "yes"))) != key(evaluate(case.with_fact(fact, "no"))):
            ask(fact)                                   # key = status, next dose, permission, insurance, verdict
# uncertain booklet entries: the same test across their candidate dates,
# and across the earliest and latest date of a partial date ("1996")
```

Unknown facts other than the one tested stay unknown during the probe, so a question that depends on another answer (e.g. "COVID-19 in the last 6 months?" depends on the risk checklist) only appears once that answer makes it matter. The follow-up screen posts the case on every click and shows or hides questions from the response, in the order of the follow-up table (requirements 1.3). That gives **one follow-up screen**, not rounds. An uncertain booklet entry whose candidates give the same answer is not asked; it shows a warning instead.

### "I don't know" and conflicts

- A decisive fact answered "unknown" → verdict `dont-know` with where to check (document and section, cantonal office, or doctor), or `doctor` where D03 says a medical order is needed (e.g. unknown status without a record).
- Precedence is coded: official document > cantonal table; cantonal text > pharmaSuisse. Rows marked "pharmaSuisse only" or "older cantonal text" add a warning.
- Pre-2027 cantonal reimbursement statements (GE, TI) are warnings only; OKP comes from KLV 2027.
- Real conflicts that precedence cannot settle are listed in `conflicts.yaml` and always return `dont-know` with both quotes (first case: tetanus after injury, D02 p.4 vs D03 p.4).

## 5. Booklet reader

1. **Capture.** File input with camera capture, several photos. Each photo is downscaled in the browser (about 2000 px long edge, JPEG) and sent **as soon as it is attached**, so reading runs while the pharmacist fills in questions 4–10.
2. **Read** (`POST /api/read-booklet`, one request per photo, in parallel). The backend calls `claude-opus-5-5` through the Anthropic Python SDK with structured output (`output_config.format`, JSON schema). The prompt describes the booklet layout (section headers in DE/FR/IT name the vaccine; columns date / product / stamp) and asks for a verbatim transcription: one entry per written row, date text as written, product text as written, lot, dose number, annotations as written (e.g. "lt. Pat.", "recopié", "1/2", "Booster"), sticker or handwriting, legibility `clear | unsure | illegible`, and date candidates where digits are ambiguous. The schema has **no fields for names, addresses or stamps**, so no personal data comes back. Effort is set low and tuned on B1–B5. On timeout or refusal the page falls back to manual entry.
3. **Normalise** (deterministic Python, same request, before the response):
   - dates: Swiss day.month.year; two-digit years resolved to the century that falls between the date of birth and the reference date, both possible → candidates; a year alone or a month and year ("1977", "1996") → partial date, never a made-up day;
   - provenance from the annotations: "lt. Pat.", "laut Patient", "selon patient" → patient-reported; "recopié", "nachgetragen", "Abschrift" → transcribed; otherwise documented. Shown and editable in the review list;
   - product → `brands.yaml` (fuzzy match with a threshold), section header as a cross-check; disagreement → uncertain;
   - sanity checks: date before birth or after the reference date, sticker expiry before the vaccination date, duplicate rows, impossible dose order → uncertain, with the reason.
4. **Review.** Editable list grouped by vaccine, uncertain rows highlighted with their reason, page thumbnail with zoom. Status per vaccine (Part B) comes from `/api/evaluate`, refreshed after each edit. The confirmed list becomes `Case.history`.

## 6. Pharmacist and patient screens

1. **Visit**: first form (10 questions) with the booklet upload on the same screen. Settings: interface language, pharmacy canton, reference date (demo override).
2. **Booklet review**: only when photos were added.
3. **Follow-ups**: one screen, live.
4. **Results**: one row per vaccine, read left to right: due or not (or "not yet, from <date>") → vaccine → allowed here or doctor → why. Expanding a row shows sources (exact quote, document, page, version, date), warnings and "Show calculation" (dT, TBE, then shingles and COVID-19).
5. **Patient explainer**: own language picker; short neutral text from `/api/explainer` (templates, no model); print stylesheet for PDF; .ics for the next dose, made in the browser.

### 6.1 Design guidelines (decided 05.12.2026)

The frontend follows two published systems, each for what it does best:

- **Look: the [Swiss design system](https://github.com/swiss/designsystem)** (Federal Chancellery, MIT licence; [Storybook](https://swiss.github.io/designsystem/)). Pharmacists in Switzerland know this look from federal and cantonal sites. We use its foundations and component markup: Noto Sans; text `#1f2937` (text-800), secondary text `#6b7280`; primary red `#d8232a` (primary-600, also the link colour) with its 50–900 scale; its spacing, grid, header, table, badge, accordion, notification and form components.
- **Interaction and content: the [NHS digital service manual](https://service-manual.nhs.uk)**. It has the patterns this tool needs that the Swiss system does not cover: question pages, check answers, error summary, warning callout and care cards.

How they map to our screens:

| Screen part | Rule |
|---|---|
| First form and follow-ups | NHS question pages and radios: a fieldset per question, the question as legend, no pre-selected answer; options "Yes", "No", then a divider "or" and "I don't know". Buttons say what happens ("Continue", "Show results"). Swiss form styling. We keep the grouped form from requirements 1.3 rather than one question per page: pharmacists are expert, repeat users and the 30-second target rules out page-by-page; the NHS manual allows grouping in that case, with a statement heading. |
| Booklet review | NHS "check answers": a summary list grouped by vaccine, a "Change" link per row whose hidden text names the entry. Uncertain rows carry the reason beside the value. |
| Errors | NHS error summary at the top ("There is a problem", "Error:" at the start of the page title), each error linked to its field and repeated beside it. |
| Results | Swiss table, one row per vaccine; status as a Swiss badge (tag) with text, never colour alone. |
| "Doctor needed" | NHS non-urgent care card pattern ("Speak to a doctor if:" + reasons), Swiss styling. No diagnosis wording. |
| Warnings (old cantonal source, uncertain entry, conflicting sources) | NHS warning callout: short heading prefixed with hidden "Important:", at most 2 per page; more warnings go into the row's expanded details. |
| Sources and Show calculation | Swiss accordion inside the row. |
| Language switch (DE/FR/EN/IT) | In the Swiss header; the patient explainer keeps its own switch. |

Content follows the NHS manual: plain language, sentence case, short sentences, no italics or underlining except links, bold only for the key word, link text without the final full stop. The same rules apply to the French and German message catalogs.

Accessibility: WCAG 2.2 level AA (the NHS manual's target): contrast 4.5:1 for text and 3:1 for large text and controls, visible focus, every control usable by keyboard, status never shown by colour alone.

Not used, by licence or because it would impersonate an official service:
- no Swiss federal logo, coat of arms, wordmark or favicon (excluded from the Swiss design system's MIT licence), and no federal name in the header; the app shows its own name and "Prototype, not an official service";
- no NHS logo, name or NHS blue as branding, no Frutiger (its free licence covers NHS organisations in England only).

Technically: the Swiss design system ships Vue components, Tailwind config and CSS (released on GitHub, no npm package confirmed), and NHS.UK frontend (`nhsuk-frontend`) ships Nunjucks macros and CSS, with no official React components. So the React app uses the Swiss CSS build (or its Tailwind config) and re-creates the few components it needs as small React components with the Swiss HTML structure. The NHS patterns are rebuilt on that markup; `nhsuk-frontend` CSS is not loaded, so the two styles never clash.

## 7. Privacy

- No database, no accounts, no localStorage of patient data; closing the tab ends the visit.
- The backend handles each request in memory and keeps nothing afterwards. Logs hold method, path, status and duration only, never bodies; uvicorn's access log is configured accordingly.
- Health answers travel only between the browser and our backend, over HTTPS. Page images are the only data that leave our system, and only to the vision model. In production: a provider agreement with zero data retention and Swiss/EU processing, or an on-premise model behind the same booklet reader. Backend hosted in Switzerland.
- Hackathon: fictional data pack only.

## 8. Speed budget (to be measured on B1–B5)

| Step | Target |
|---|---|
| Photos attached → entries back (pages in parallel, overlapping the first form) | ≤ 15 s |
| Evaluate 8 vaccines with probing (server time) | < 50 ms |
| Follow-up click → updated questions and results (round trip) | < 150 ms |
| Submission → answer, booklet included | ≤ 30 s, hard limit 60 s |

If reading is too slow: lower effort, split double pages into halves, or a faster model (team decision, measured first).

## 9. Testing

All with pytest, run in CI on every push.

- **Unit**: age boundaries (day before the 65th birthday), interval maths (29 February), each rule type.
- **Golden cases**: B1–B5 with expected results written by the team from the documents, plus about 20 edge cases (under 16, pregnant, GR follow-up doses only, NE shingles over 65, AR autoimmune, FR polio combination, RSV not reimbursed, unknown basic immunisation, no booklet, fever). Also one case per review fix: a gate on a vaccine with nothing due (B1 with fever: dT stays "nothing due"); a series in progress (B2: shingles dose 2 from 15.12.2026 → "not yet"); year-only dates (B2 1977, B3 1968, B4 1996); a patient-reported dose (B3 "lt. Pat." → only 2 documented dT doses); last dT dose before 16 (B5); "follow-up doses only" with a first dose (→ doctor) and with a later dose (B5 dT booster in VD → allowed). Starting table: design-review.md §5.1.
- **Invariants** (property tests): nothing due never gives doctor, postpone or I don't know; under 16 always gives doctor; a T-only dose counts toward dT.
- **Citations**: every quote found in its PDF; every fired rule has a citation.
- **Languages**: the engine has no language input; a test renders every reason code in DE and FR.
- **Booklet reader eval**: hand-labelled B1–B5 entries; measure exact-match rate and "uncertain instead of wrong" rate. A confidently wrong date is the failure that counts.
- **API contract**: CI regenerates the TypeScript types from the OpenAPI schema; the frontend type check fails if the two drift.

## 10. Repository layout

```
Data/                         data pack (unchanged)
knowledge/                    see §3
backend/
  pyproject.toml
  navigator/
    engine/                   models, age, intervals, rule types, pipeline, probe (no web imports)
    booklet/                  model call, prompt, schema, normaliser
    render/                   message catalogs → text, patient explainer
    knowledge/                compile, verify citations, load bundle
    api.py                    FastAPI app, serves the built frontend
  tests/                      unit, golden (B1–B5 + edge cases as YAML), citations, i18n, booklet eval
frontend/                     React + Vite + TypeScript; src/api/types.ts generated from OpenAPI
```

## 11. Build order

Four workstreams can start at once: **K** knowledge coding (the biggest manual job), **E** engine (Python), **B** booklet reader (Python), **U** frontend and explainer (React).

0. Skeleton: FastAPI app with `/api/meta`, Vite frontend, generated types, one container. (E, U, first hour)
1. Vertical slice: dT and TBE end to end (rules + citations + engine + results row + Show calculation) with golden tests. (K, E, U)
2. Booklet reader on B1–B5 with the review list. (B, from hour 0)
3. The other six vaccines as data rows; canton conditions; OKP. (K, E)
4. Probing, live follow-up screen, "I don't know" paths. (E, U)
5. Patient explainer DE/FR, print, .ics; then EN/IT. (U)
6. Demo script on B1–B5, timing check, warnings pass.

## 12. Open questions added by this design

- Frontend: React + Vite (assumed). Server-rendered pages (Jinja + HTMX) would keep the team in Python only, at the cost of a less fluid follow-up screen. The Swiss design system's own components are Vue (§6.1); a Vue + Vite frontend could use them directly instead of re-creating them in React.
- §6.1 values not yet checked in the Swiss Storybook: breakpoints, spacing scale, status (success/warning/error) colours, and whether it states an accessibility level (eCH-0059). Read them before building the first screen.
- dT, last dose given before age 16 (B5: at 11): the design proposes the next booster at age 25 (D01 p.14). Confirm.
- Patient-reported and transcribed doses (B3 "lt. Pat.", B2 "recopié"): do they count toward basic immunisation? Until answered they don't; they are shown, and the basic-immunisation question is asked (D01 p.21: undocumented earlier doses → antibody check or treat as unvaccinated).
- "Follow-up doses only" cantons (GR, VD): is every later dose, boosters included, a follow-up dose, so that only a person's first dose of the vaccine needs a doctor? The design assumes yes.
- The full list of decisions still open is in design-review.md §7.
- Cantons whose condition is "healthy persons" or "without particular risk" (BE, FR, GL, GR, LU, NE…): may the pharmacy vaccinate a person whose recommendation comes from a chronic disease? Until answered, the engine adds a warning.
- OKP for a combination product given partly for a non-covered reason (e.g. dTpa where the pertussis part protects an infant): return "unknown, check D02 §4.1–4.2" until clarified.
