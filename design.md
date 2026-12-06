# PointVaccin – System design

Proposed 05.12.2026; stack decided the same day: **Python backend**. Revised 05.12.2026 with fixes F1–F6 from the [design review](design-review.md) (verdict in two steps, "not yet", partial dates, dose provenance, dT before 16, first dose). Builds on [requirements.md](requirements.md). Explainer pages: [system design](https://claude.ai/artifact/M3tik5HYm17wYxXPdxwCx1) (`docs/system-design.html`) and [one counter visit](https://claude.ai/artifact/4M7HZthP2FUWkQVfLE6Seg) (`docs/counter-visit.html`).

Updated 05.12.2026 to match what was built (pull `774bd2c` → `79d75e8`): QR phone upload through a Cloudflare tunnel, a server-rendered A4 handout from `pdf-design/`, a booklet reader that leaves unsure values empty, and the reworked results, follow-up and explainer screens. Change explainer: `docs/changes-2026-12-05.html`. Upload details and decision log: [docs/phone-upload-and-tunnel.md](docs/phone-upload-and-tunnel.md).

Updated 05.12.2026 after Marek's `9076d57`: the A4 handout is in one language (template words in `pdf-design/labels/`), and official texts are never translated (principle 7).

Updated 05.12.2026 after the customer feedback (`18fbcef`, `a0ba2fc`): the visit stops under 11 (§6), a Confirm button in the booklet review (§5), `/api/read-intake` listed in the API; the data contract and §9 follow the code and tests.

## In one paragraph

Every decision comes from a **deterministic rules engine** that reads a **versioned knowledge bundle**. The team writes the bundle by hand from the data pack, and every rule carries an exact quote. The engine is a pure Python package behind a **FastAPI backend that keeps no visit data**: the browser posts the case, gets results and the remaining questions back, and posts again on every follow-up click. Nothing is stored on either side. The one exception is a phone upload: booklet photos taken on a phone wait in the server's memory until the pharmacist's browser has fetched them (seconds, never more than 15 minutes). A language model is used in one place only: reading booklet photos into a verbatim list, which the pharmacist checks. Explanations and the A4 handout come from templates in DE, FR, EN and IT, rendered by the backend after the decision, so the decision is the same in every language.

## 1. Design principles

1. **Rules are data.** Each vaccine is a YAML file built from a small set of rule types (age band, risk-condition list, interval from last dose, seasonal dose, single dose, series). Code holds the rule types; data holds the vaccines.
2. **Language models stay at the edges.** One reads booklets: verbatim text and dates, marked uncertain where unsure, never statuses. The engine computes every status, date, permission and insurance result.
3. **Three-valued facts.** Every health fact is `yes`, `no`, `unknown`, or not asked yet. Rules carry `unknown` through instead of guessing. Pharmacist answered "unknown" and the fact decides → "I don't know" or "doctor needed".
4. **Every output carries its sources.** Each fired rule records its rule id, citation ids and the inputs it used. "Why", "Sources" and the calculation under "More information" are all built from this trace.
5. **Stateless, with one exception.** No database, no patient storage, no request-body logs. The visit lives in browser memory; each request carries the whole case. The exception is the phone upload session (§5): photos stay in the server process's memory until the browser has fetched them once, and never longer than 15 minutes, so the server runs **one worker**. The backend renders the A4 handout as HTML and the browser prints it to PDF.
6. **Codes, not sentences.** The engine has no language input. It returns reason codes and parameters; a separate renderer turns them into text afterwards.
7. **Official texts are never translated** (Marek, 05.12.2026). Quotes from official documents (BAG, EKIF, KLV, cantons, pharmaSuisse), the official risk-condition lists, document titles and booklet entries as read are shown word for word in their original language, in the app and on the handout. They carry `translate="no"` (app: quotes, source lines, risk lists; handout: source list, booklet entries), so not even the browser's page translation changes them. An official text is the legal basis of a decision; a translation of it is no longer the source we cite. Our own explanations are translated and point to the original quote. Official versions in other languages, when added, become separate sources with their own language.

## 2. Architecture

Data flow (the diagram is in `docs/system-design.html`):

1. **Build time.** The team reads the data pack and writes rules with exact quotes (YAML). A compile step adds the spreadsheet tables, verifies everything and produces `knowledge.bundle.json`, which the backend loads at start.
2. **Pharmacist browser.** Screens only. Booklet photos come from a file drop or from the phone (QR code); each goes to the backend for reading as soon as it is there. The reviewed doses, the first form and the follow-up answers make up the case, which is posted to the backend on submit and again on every follow-up click. The browser prints the handout the backend renders, and shows upcoming dose dates.
3. **Phone.** Optional second device. It opens `/m/{id}` from the QR code, takes one photo per booklet page, scales and re-encodes it (which drops EXIF/GPS) and uploads it at once. It never sees results.
4. **Backend (Python, one worker).** The rules engine evaluates the case; the renderer turns its codes into text in the interface language; the handout renderer fills the `pdf-design/` template; the booklet reader calls the vision model (in a thread, so a read never holds up the worker's other requests) and normalises what comes back. Each request is handled in memory and forgotten, except phone photos in an upload session (read once, at most 15 minutes).
5. **Network.** Both devices need the same public HTTPS address, because `localhost` does not exist on the phone. For demos this is a Cloudflare quick tunnel to the laptop running the server (see "Deployment" below).
6. **Vision model.** Page images are the only data that leave our own system (Cloudflare carries them in transit when the tunnel is used). A photo of a filled paper questionnaire would too, through `/api/read-intake`, which the app no longer links to.

| Component | Job | Runs | Built with |
|---|---|---|---|
| Knowledge bundle | All rules, tables, citations, translations, with a version and hash | Loaded by the backend at start | YAML + generated JSON, validated with pydantic |
| Rules engine | Case → results + decisive questions + trace | Backend, as a pure package (no web or I/O imports) | Python 3.12, pydantic v2, dateutil |
| Text renderer | Reason codes → sentences in DE/FR/EN/IT, patient explainer | Backend, after the engine | Python, message catalogs |
| Booklet reader | One page image → model → normalised, flagged doses | Backend | Anthropic Python SDK + pure-Python normaliser |
| Upload sessions | QR code, phone photos held until fetched once, 15-minute expiry, 30 s sweep | Backend, in process memory (`upload.py`) | FastAPI router + lifespan task, `qrcode` |
| Handout renderer | Evaluation + visit → case JSON → A4 HTML (5 statuses, details, timeline, record, sources) | Backend (`render/handout.py`, `render/pdfdesign.py`) | Jinja2 template and `render.py` from `pdf-design/`; the template's own words from `pdf-design/labels/<lang>.json` |
| API | `/api/evaluate`, `/api/read-booklet`, `/api/explainer`, `/api/handout`, `/api/handout.pdf`, `/api/briefing`, `/api/read-intake`, `/api/upload-sessions/*`, `/api/meta`, `/api/demo/*`, `/api/health` | Backend | FastAPI, uvicorn |
| Pharmacist UI | Visit with QR upload, booklet review, follow-ups, results, settings, explainer, handout and pharmacist briefing print | Browser | Plain HTML, CSS and JavaScript (`frontend/index.html`, `app.js`), served by the backend; look and patterns per §6.1 (Swiss design system + NHS service manual) |
| Phone page | Take and send booklet photos | Phone browser | Plain HTML and JavaScript (`frontend/m.html`, `m.js`) |

**Why a Python backend that keeps no visit data:** rules, citations, renderer and the model's API key live in one place, the engine matches requirements 1.3, and the team can write and test rules in one language. Each request carries the whole case, so no visit session is kept: a follow-up click is one POST, well under 150 ms. The engine package has no FastAPI imports, so tests and scripts call it directly. Upload sessions are the only server state; they hold photos, never the case.

### API

```
POST /api/evaluate      { case, lang }                   → results (codes + rendered text), questions, knowledge_version
POST /api/read-booklet  one page image (multipart)       → raw entries + normalised doses with flags
POST /api/explainer     { case, lang }                   → patient text: due vaccines × 4 sourced rows, reminders
POST /api/handout       { case, lang, pharmacy, advisor } → A4 handout HTML, header X-Handout-Pages
POST /api/handout.pdf   same                             → PDF, only where Playwright + Chromium are installed (else 501)
POST /api/briefing      { case, lang, pharmacy, confirmed, manual, note } → pharmacist briefing HTML, one or two A4 sheets (screen language)
POST /api/read-intake   photo of a filled paper questionnaire → visit fields read with certainty, the rest listed to check (not linked from the app)
GET  /api/meta                                           → knowledge version and date, cantons, vaccines, question catalog
GET  /api/demo/{B1…B5}                                   → demo booklet doses (fictional data pack)
GET  /api/health

POST   /api/upload-sessions                 laptop → id, token, upload URL, QR code (SVG), expiry
GET    /m/{id}?t=…                          phone page
POST   /api/upload-sessions/{id}/connect    phone
POST   /api/upload-sessions/{id}/images     phone: JPEG/PNG/HEIC/HEIF, ≤ 10 MB, ≤ 12 per session
POST   /api/upload-sessions/{id}/done       phone
GET    /api/upload-sessions/{id}/events     laptop: Server-Sent Events (hello, phone_connected, image, done, expired)
GET    /api/upload-sessions/{id}            laptop: polling fallback (connected, count, done)
GET    /api/upload-sessions/{id}/images/{n} laptop: read once, a second request gets 410
DELETE /api/upload-sessions/{id}            laptop: session and any unfetched photo removed
```

Every upload call checks the session token (32 random bytes, constant-time compare). The laptop listens to the event stream; if the server's `hello` event has not arrived after 4 s (a Cloudflare quick tunnel holds the stream back), it polls every 1.5 s instead.

FastAPI serves the frontend, the handout fonts (`/handout-fonts`) and the phone page as static files, so the whole app is one process.

### Deployment

Run **one** uvicorn worker (`--workers 1`): upload sessions live in one process's memory. Behind a proxy, `--proxy-headers` lets the app build the QR code with `https`; `PUBLIC_BASE_URL` overrides the address. The reader's `ANTHROPIC_API_KEY` comes from the environment or a git-ignored `.env` (project folder or up to five parents; the environment wins).

| Option | Status | Notes |
|---|---|---|
| Laptop + Cloudflare quick tunnel (`cloudflared tunnel --url http://localhost:8000`) | Used for demos | Free; random `*.trycloudflare.com` address that changes at every start; anyone with the address can use the app (no login) |
| Laptop + named tunnel | Documented | Stable address; needs a domain on Cloudflare |
| Cloudflare Containers (`Dockerfile`, `wrangler.jsonc`, `deploy/cloudflare/worker.js`) | Prepared, not deployed | A Worker forwards every request to one container instance (`max_instances: 1`); Workers Paid plan; API key as Worker secret |
| Cloudflare Pages or plain Workers | Rejected | Pages cannot run Python; Workers would need a rewrite and would store photos on Cloudflare |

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

The A4 handout's own words (section titles, table heads, status labels, lead sentences, page numbers) are not in `messages/`: they live in `pdf-design/labels/{de,fr,en,it}.json`, outside the bundle, so each text has one home and the template's words change without a bundle rebuild (Claude in Marek's session, 05.12.2026).

`python -m navigator.knowledge.compile` (openpyxl for the spreadsheets, PyYAML, pydantic validation) compiles all of it into `knowledge.bundle.json` and **fails the build** when:
- a quote in `citations.yaml` is not found in the text of its PDF (whitespace-normalised pypdf output; one pinned reader everywhere, because readers order multi-column pages differently and the result goes into the bundle's version; Giulio, 05.12.2026);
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

Pydantic models. The frontend is plain JavaScript with no generated types; `test_api.py` and `test_frontend.py` keep the two sides in step.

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
    product_as_read: str | None = None                  # review only, never in results
    date_as_read: str | None = None                     # shown in the review when the date must be entered by hand
    flags: list[str] = []                               # why a reading is uncertain, e.g. date-check-manually (display only)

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

class PlannedDose(BaseModel):                           # one dose of the plan (§4, Dose plan)
    vaccine: VaccineId
    date: date                                          # the reference date for doses due today
    latest: date | None = None                          # end of the source's window (TBE dose 3)
    where: Literal["here", "doctor"]
    step: Literal["series", "booster", "season", "single"]
    dose_no: int | None = None; of: int | None = None   # series: dose 2 of 3
    trigger: Literal["schedule", "age"] = "schedule"    # age: starts with a birthday (RSV at 75)
    cite: list[str] = []

def evaluate(case: Case, kb: Bundle) -> Evaluation: ...   # results, questions, plan, knowledge_version
```

### Pipeline per vaccine

| Stage | Decides | Main sources |
|---|---|---|
| Gates | Under 16 → doctor at once, for every vaccine. Fever → postpone. Pregnancy, immunodeficiency, autoimmune (canton), contraindication, post-exposure → doctor. Apart from under 16, a gate only affects a vaccine with a dose due now (see Verdict) | D03 p.3–4, National_2027, Cantons sheet |
| Recommendation | Recommended for this person? (age, risk list, exposure, TBE area) | D01, D05 |
| Status | Up to date / booster due / catch-up / series in progress (next dose of a started series not due yet) / information missing. Short-circuits: if up to date, recommendation facts are not needed. Doses count by provenance as the vaccine file says (patient-reported and transcribed doses don't count toward basic immunisation for now). A partial date gives a definite status when its readings lead to the same answer; otherwise it is probed like an entry with candidate dates. Its readings are its earliest and latest day, plus the day before and the day of any birthday inside it at which a rule's age-at-dose band changes (11, 16, 25, 65: `AGE_AT_DOSE_BANDS`), because the dT interval jumps at 65 and a mid-year dose can give another answer than both ends | D01 schedules, D01 p.21 |
| Next dose | Date from the coded interval, with a calculation trace (a window where the source gives one: TBE dose 3 from 6 to 12 months after dose 1, D01 p.22, and never before 5 months after dose 2; when a late dose 2 pushes that past month 12, a single date); from a partial date, the earliest and latest result. Also whether the due dose is a **first dose** (no countable earlier dose with the vaccine's antigen) or a follow-up dose | D01 p.14–15, 22, 30, 15 |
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
# and across the readings of a partial date ("1996"): first and last day, and both sides of an age-band birthday
```

Unknown facts other than the one tested stay unknown during the probe, so a question that depends on another answer (e.g. "COVID-19 in the last 6 months?" depends on the risk checklist) only appears once that answer makes it matter. The follow-up screen posts the case on every click and shows or hides questions from the response, in the order of the follow-up table (requirements 1.3). That gives **one follow-up screen**, not rounds. An uncertain booklet entry whose candidates give the same answer is not asked; it shows a warning instead. The readings of at most four entries per vaccine are combined: the four whose latest reading is most recent, since most rules read the last dose. Any older uncertain entry is tried on its own (the others at their first reading) and asked if it changes the result, else it gets the same warning; no entry is fixed to one reading silently.

### "I don't know" and conflicts

- A decisive fact answered "unknown" → verdict `dont-know` with where to check (document and section, cantonal office, or doctor), or `doctor` where D03 says a medical order is needed (e.g. unknown status without a record).
- A `dont-know` result always names what decides it. The renderer reads its reasons through `OPEN_CODES` (`render/text.py`), which says who can settle each kind: the person (a gate or recommendation fact), the booklet entry (with its possible dates, which the engine passes for display only), the canton, or a doctor or the canton (sources in conflict). The screen shows "Open: <fact or entry>" instead of a bare "I don't know", and the details start with what to clarify, with whom, and the source. An invariant test checks this for random cases and B1–B5 in all four languages.
- Precedence is coded: official document > cantonal table; cantonal text > pharmaSuisse. Rows marked "pharmaSuisse only" or "older cantonal text" add a warning.
- Pre-2027 cantonal reimbursement statements (GE, TI) are warnings only; OKP comes from KLV 2027.
- Real conflicts that precedence cannot settle are listed in `conflicts.yaml` and always return `dont-know` with both quotes (first case: tetanus after injury, D02 p.4 vs D03 p.4).

### Dose plan: the rules replayed

The verdict answers one question per vaccine: is a dose due today, and if not, when is the next one. The handout and the reminders also need the doses after that (TBE doses 2 and 3, the boosters after today's dose, next year's flu). `engine/plan.py` gets them from the same rules instead of a second schedule (Marek asked for it, 05.12.2026, after a Neuchâtel test case showed one TBE dose on the timeline):

1. Start from today's result. Due (give here, postpone, doctor) → a dose today; not yet with a date → a dose on that date. A result waiting for an answer (pending, I don't know) is not planned.
2. Treat the dose as given (the kind the rules ask for: PCV20 for pneumococci, subunit for zoster, d/T for dT) and evaluate the vaccine again with the same pipeline on that date, then on the date it returns. Each planned dose carries where it is given on that date (the canton and gates apply there too) and the rule's citations.
3. Facts about today only (fever, an injury, a recent COVID-19 infection) count as "no" on later dates. A vaccine not recommended today is checked again on each coming birthday, so an age recommendation appears (RSV from 75).
4. Each vaccine is followed until its first dose more than 10 years away, so the booster after a series is shown once. Without a booklet, or under 16, only today's doses are listed.

A test checks that every planned dose is what the engine says on that date once the earlier doses are given. Several doses due today are listed together: the Swiss vaccination plan allows different vaccines at the same visit and needs no interval between inactivated vaccines (D01 p.43, 5 a), cited on the handout.

## 5. Booklet reader

1. **Capture.** One box on the visit screen holds a QR code and a drop zone; there is no choice to make first. No upload means no booklet; the demo booklets B1–B5 sit behind a link under the box.
   - **Phone (QR code).** The laptop creates an upload session and shows its QR code. The phone opens `/m/{id}`, takes a photo of each page, scales it to at most 2400 px, re-encodes it as JPEG 0.85 (which drops EXIF and GPS) and sends it at once. The laptop learns of each photo from the event stream or by polling, fetches it once (the server drops it in the same step) and passes it to the same path as a dropped file. When the phone presses "done", the laptop deletes the session. Measured through the tunnel: upload → on the laptop → gone from the server in 0.7–0.9 s.
   - **File drop.** Several photos at once, from the laptop.
   - Either way each photo is downscaled in the browser (about 2000 px long edge, JPEG) and sent to the reader **as soon as it is there**, so reading runs while the pharmacist fills in questions 4–10.
2. **Read** (`POST /api/read-booklet`, one request per photo, in parallel). The backend calls `claude-opus-5-5` through the Anthropic Python SDK with structured output (`output_config.format`, JSON schema) at **high effort**: reading every digit right matters more than speed. The call is streamed with `max_tokens` 64000 (thinking and answer together; a page that needs more is stuck, not long) and a **120 s limit per page**, then manual entry; the token count of each read is logged, never its content. The prompt describes the booklet layout (section headers in DE/FR/IT name the vaccine; columns date / product / stamp) and asks for a verbatim transcription: one entry per written row, date text as written, product text as written, lot, dose number, annotations as written (e.g. "lt. Pat.", "recopié", "1/2", "Booster"), sticker or handwriting; a month written as a word or Roman numeral is copied as written, and a box with several dates comes back as one entry per date, legibility `clear | unsure | illegible`. For every row the model also sets `date_certain` and `dose_certain`: true only at about 95 % confidence or more, never guessed and never fitted to the other rows, the sticker or the birth year. Date candidates are listed only for an uncertain date. The schema has **no fields for names, addresses or stamps**, so no personal data comes back. On timeout or refusal the page falls back to manual entry.
3. **Normalise** (deterministic Python, same request, before the response):
   - **accuracy rule:** a date that is not certain, illegible or unreadable is never used, not even as candidate dates. The dose gets no date (`UnknownDate`) and the flag `date-check-manually`, which replaces the other date flags; what was read, with any candidate readings, is kept in `date_as_read` as a hint. A dose number that is not certain is left empty with `dose-check-manually`;
   - dates: Swiss day.month.year; two-digit years resolved to the century that falls between the date of birth and the reference date, both possible → candidates; a year alone or a month and year ("1977", "1996") → partial date, never a made-up day. Month words in DE/FR/IT/EN with their short forms ("3. April 2015", "1er avril 15", "12 marzo 2010"), Roman months ("3.IV.2015") and year-first dates ("2015-04-03") are read too. Day and month are swapped only when the date as written cannot exist and the swapped one can ("4.15.2016" → 15.04.2016), flagged `day-month-swapped` for the pharmacist to confirm (Marek, 05.12.2026). Several dates in one box become one dose each (`several-dates-in-box`);
   - dose markings: "1/3", "2. Dosis", "1re dose", "dose 2", "2ª dose", "zweite Dosis" → dose number (and series length from "1/3"); "Booster", "Rappel", "Auffrischung", "richiamo" in the dose, note or product field → booster;
   - provenance from the annotations: "lt. Pat.", "laut Patient", "selon patient" → patient-reported; "recopié", "nachgetragen", "Abschrift" → transcribed; otherwise documented. Shown and editable in the review list;
   - product → `brands.yaml` (fuzzy match with a threshold), section header as a cross-check; disagreement → uncertain;
   - sanity checks: date before birth or after the reference date, sticker expiry before the vaccination date, duplicate rows, impossible dose order → uncertain, with the reason.
4. **Review.** Editable list grouped by vaccine, uncertain rows marked with their reason (status style, provenance as plain text), page thumbnail with zoom. A row without a usable date reads "Datum eintragen" with what was read and an "Eintragen" button; the list counts the values still to enter. The edit form has the masked date field (§6), a dose number field and a booster tick box, both showing what the row shows, also a number counted from the dates. Saved unchanged, a counted number stays counted (it follows a corrected date); changed, it becomes the entry's own number, as if written in the booklet (keeping the series length, "2 of 3"); both emptied, the count from the dates applies again (Marek, 06.12.2026). A doubtful row with nothing to choose or type (no date candidates, a known product, no missing value) also gets a **Confirm** button next to "Change": the pharmacist compared it with the booklet, so its flags clear, "Checked against the booklet and confirmed" is shown and the case is evaluated again. The confirmation stays in the page; the engine never receives it (Sabrina Baloul's feedback, implemented by Alex210604, 05.12.2026). Entries are listed in date order with **no status and no recommendation**: those come with the results, after the follow-up questions (Marek, 05.12.2026). Each dose carries its place in the series, e.g. "dose 2 of 3" or "booster", from `series` in the `/api/evaluate` answer (`booklet/series.py`, display only, the engine counts doses itself): a number or booster word written in the booklet wins and the count continues from it; otherwise doses are numbered in date order up to the documented series length (TBE 3 at 0, 1 and 6–12 months, D01 p.22; shingles subunit 2, D01 p.15; MenB 2, D01 p.14; dT basic immunisation 3, D01 p.15) and every later dose is a booster, marked "from the dates". An interrupted series is continued, not restarted (D01 p.21); a TBE dose outside the 12-month window is marked late. dT doses form the basic series only when 12 months or less apart, so lone adult boosters get no guessed number (Claude's choice, the window is not in the sources). Flu, COVID-19, pneumococci and RSV are not numbered unless the booklet says so. The confirmed list becomes `Case.history`.

## 6. Pharmacist and patient screens

1. **Visit**: first form (10 questions, requirements 1.3) in this order: the booklet upload box (QR code + drop zone) first, then date of birth, canton, requested vaccines and the health questions. The paper questionnaire is a header link next to Settings that opens it in a new tab in the page language (it prints only from its own Print button; the Print button and the tab title stay in the page language when the sheet is switched to the patient's), since sheets are printed in batches rather than at every visit; the QR poster page and its `/api/intake-qr` endpoint are removed, and reading a filled sheet is no longer linked from the app (Giulio, 05.12.2026). Date of birth, canton and the health-question heading carry no hint text, and the page has no footer (Giulio, 05.12.2026). **Under 11 the visit stops**: the date-of-birth field shows an error callout (refer to a doctor), Continue is disabled and the visit cannot be submitted, so no results, explainer or handout are produced; age is taken on the reference date. From 11 to 15 the under-16 warning shows and the engine sends every vaccine to the doctor (Sabrina Baloul's feedback, implemented by Alex210604, 05.12.2026). The birth date is a text field with a DD.MM.YYYY mask and a calendar popover; it commits on blur, Enter or 8 digits and updates only the age line, so slow typing never resets it. Radios and checkboxes respond on their whole row. The interface language is a picker in the header, next to the paper questionnaire link (Marek, 05.12.2026). Settings: pharmacy canton, reference date (demo override), and the handout's sender (pharmacy name, address, phone, website; advisor name and role; memory only).
2. **Booklet review**: only when photos were added (§5 step 4).
3. **Follow-ups**: one screen, live, as **one compact table**. The question stem is shown once; each fact is a row with a short label, inline yes / no / don't know radios, the vaccines it affects and the official list. The full question stays as the row's accessible description. Entry date questions use the same row layout. Answered rows stay visible after the last answer and fold only when the pharmacist uses the fold button.
4. **Results**: one row per vaccine with two separate columns: **Due?** (status and next dose, or "not yet, from <date>") and **Here today?** (the verdict), so a due dose with an open verdict no longer reads as a contradiction. All six columns have fixed proportions, and headings and cell text share a left edge. On narrow screens the table scrolls horizontally, retaining its scroll position as answers update. A `dont-know` verdict reads "Open: <deciding fact or entry>" (§4). Expanding a row shows what to clarify first (if open), sources (exact quote, document, page, version, date), and warnings. The vaccine status and dose dates that are due now are bold. Future dates use muted text. A separate underlined "More information" button opens the calculation or the reason behind it. Requested vaccines keep their text label. The results footer shows the calculation time.
5. **Patient explainer**: own language picker; text from `/api/explainer` (templates, no model). Only vaccines that are due and recommended are shown (give here, postpone, doctor), each with exactly four rows: **Benefit, Risks, Worth it?** (as the official recommendation states it) and **Process** (with the case's own date). Every row has its own source line (document and page), from a fixed per-vaccine table of citation ids (`CITES` in `render/explainer.py`). The explainer labels later dates as estimates from the dose plan (§4): every planned dose within a year, then the next dose of each vaccine. It explains in the patient language that earlier doses are assumed to be given as planned and asks the patient to confirm the timing with the pharmacist before booking. Where, cost and what to bring are left to the pharmacist and the handout. The explainer has **one** print button, which prints the A4 handout (item 6), never the on-screen page. Under it, "Send the PDF by e-mail" is a mock-up: the address never leaves the page and nothing is sent; a note says so (Marek, 05.12.2026). Why the explainer and the handout differ: `docs/bugfixes.md`.
6. **A4 handout**: "Drucken oder als PDF speichern" ("Print or save as PDF") posts the case to `/api/handout`, opens the result in a new tab and opens the print dialog once the fonts have loaded ("Save as PDF"); no Chromium is needed on the server. If a page overflows A4, the pharmacist is told. The handout (template in `pdf-design/`, designed once; the backend only fills its data) has: page 1 with a lead sentence and every vaccine sorted by urgency in five statuses (due, to clarify, optional, up to date, not needed, shown by shape and word, never colour alone), with a right gutter and space for long status labels to wrap alongside their symbols; question-headed detail blocks (Why for you? How does it work? What can happen? What does it cost?) whose answers keep their citation ids; a timeline "What comes next" built from the dose plan (§4): stops for now, each month within a year, then each year; two lanes, "here at the pharmacy" and "at your doctor's" (the second only when a dose goes to the doctor); series doses as "dose 2/3", boosters, and the window end where the source gives one; beyond a year each vaccine shows only its next dose, and flu and COVID-19 after their next season become one line "then every year from 15.10."; more than five stops wrap into a second row; with two or more shots due here today, a line that they may be given at one visit, with its source (D01 p.43) kept untranslated; every booklet entry as read, uncertain ones flagged; sources with dates, including the canton; a signature line. The sender is the pharmacy, never a manufacturer or the federal government. Engine → handout status: verdict give-here, postpone or doctor → due; pending, dont-know or info-missing → to clarify; on-request → optional; not-recommended or outside-scope → not needed; otherwise up to date. When the booklet record does not fit beside the last detail block, the closing sections start their own page (B1 on 05.12.2026: 3 pages, as the reference). The handout is in **one language**, named in the case as `document.lang` (the request's `lang`); a missing or unknown language is an error, never a fallback (Marek, 05.12.2026). Content comes from the message catalog in that language, the template's own words from `pdf-design/labels/<lang>.json`; the template holds no literal words, only `t("key")`, so a page cannot mix languages. A new word on the handout goes into all four label files. Source titles and booklet entries stay word for word (principle 7).
7. **Pharmacist briefing** (Marek, 06.12.2026): for a visit an assistant ran, the results screen's "Pharmacist briefing" button ("Übergabeblatt", "Fiche de transmission", "Scheda di consegna") first opens a **handover note** field under the results (optional, up to 2000 characters, kept in the page only); "Print briefing" then posts the case, the ids of booklet entries the assistant confirmed or typed in, and the note to `/api/briefing` and prints the page like the handout. The note is printed as written, line breaks kept, in a grey box "Handover note" above Check first (Marek, 06.12.2026). It is for the pharmacist who takes the client over straight after, so nothing is asked again and there is no QR code to reopen the case. Look: the app's own screens, not the client's handout (Marek, 06.12.2026: "really close to the design of the website"): `app.css` colours and font stack, the PointVaccin logo and prototype tag in the header, status marks with a left rule (red give here; dark doctor, postpone, open, answer the questions; grey otherwise), the warning callout, the results table heads, uncertain booklet rows in light red with a red rule. Order on the page: **Check first** (red callout, grey when nothing is open: safety answers yes or unknown, general warnings, open results with what decides them (one line per reason, listing every vaccine it holds up), booklet entries still unsure with their flags, entries confirmed against the booklet; "nothing open" otherwise); **Decision today** (every vaccine in action order give here, postpone, doctor, open, not yet, nothing due, with today's dose "1/3" or booster from the dose plan, the one-line reason the results screen shows, and insurance or the next date); **Questions and answers** (every question of the visit as a bullet in short form, "Pregnant?", with its choices Yes / No / I don't know and the chosen one marked like the app's radio button, red when a safety question is answered yes or unknown; the six safety questions first, then the follow-ups, side by side; no question explanations: the pharmacist knows them); **Booklet as read** (booklet order, entry text word for word with translate="no", dose numbering, unsure / confirmed / entered by hand). Rule, quote and calculation of each line stay in the app. Language: the screen's (`lang`), content from the catalog, the template's own words `brief.*` in `pdf-design/labels/<lang>.json`; template `pdf-design/templates/briefing.html.j2` holds no literal words and flows over as many sheets as it needs: readable spacing comes first, two sheets are fine (Marek, 06.12.2026; B2 prints on two, B3 with 17 entries on three); table heads repeat, signatures and footer stay together. Titles without slashed gender forms: "Pharmacist briefing", "Übergabeblatt Impfberatung", "Fiche de transmission – vaccination", "Scheda di consegna – vaccinazione". Data built by `render/briefing.py`, never stored. The footer says to shred it: it carries health data.

### 6.1 Design guidelines (decided 05.12.2026)

The frontend follows two published systems, each for what it does best:

- **Look: the [Swiss design system](https://github.com/swiss/designsystem)** (Federal Chancellery, MIT licence; [Storybook](https://swiss.github.io/designsystem/)). Pharmacists in Switzerland know this look from federal and cantonal sites. We use its foundations and component markup: Noto Sans; text `#1f2937` (text-800), secondary text `#6b7280`; primary red `#d8232a` (primary-600, also the link colour) with its 50–900 scale; its spacing, grid, header, table, badge, accordion, notification and form components.
- **Interaction and content: the [NHS digital service manual](https://service-manual.nhs.uk)**. It has the patterns this tool needs that the Swiss system does not cover: question pages, check answers, error summary, warning callout and care cards.

How they map to our screens:

| Screen part | Rule |
|---|---|
| First form and follow-ups | NHS question pages and radios: a fieldset per question, the question as legend, no pre-selected answer; options "Yes", "No", then a divider "or" and "I don't know". Buttons say what happens ("Continue", "Show results"). Swiss form styling. We keep the grouped form from requirements 1.3 rather than one question per page: pharmacists are expert, repeat users and the 30-second target rules out page-by-page; the NHS manual allows grouping in that case, with a statement heading. |
| Follow-ups (as built) | One compact table instead of a fieldset per question: stem once, one row per fact with a short label and inline Yes / No / I don't know radios; the full question is the row's accessible description. Chosen for speed at the counter. |
| Booklet review | NHS "check answers": a summary list grouped by vaccine, in date order, a "Change" link per row whose hidden text names the entry. Uncertain rows carry the reason beside the value. No status here (§5 step 4). |
| Errors | NHS error summary at the top ("There is a problem", "Error:" at the start of the page title), each error linked to its field and repeated beside it. |
| Results | Swiss table, one row per vaccine. Status as built: one `.status` style everywhere (bold text with a coloured left rule) instead of badges or pills, never colour alone, no emoji. Requested and live-vaccine notes are plain small text. |
| "Doctor needed" | NHS non-urgent care card pattern ("Speak to a doctor if:" + reasons), Swiss styling. No diagnosis wording. |
| Warnings (old cantonal source, uncertain entry, conflicting sources) | NHS warning callout: short heading prefixed with hidden "Important:", at most 2 per page; more warnings go into the row's expanded details. |
| Sources and dose information | Swiss accordion inside the row. |
| Language switch (DE/FR/EN/IT) | In Settings (Giulio, 05.12.2026); the patient explainer keeps its own switch. |

Content follows the NHS manual: plain language, sentence case, short sentences, no italics or underlining except links, bold only for the key word, link text without the final full stop. The same rules apply to the French and German message catalogs.

Accessibility: WCAG 2.2 level AA (the NHS manual's target): contrast 4.5:1 for text and 3:1 for large text and controls, visible focus, every control usable by keyboard, status never shown by colour alone.

Not used, by licence or because it would impersonate an official service:
- no Swiss federal logo, coat of arms, wordmark or favicon (excluded from the Swiss design system's MIT licence), and no federal name in the header; the app shows its own wordmark logo, PointVaccin (`frontend/brand/logo-pointvaccin.png`, from Sabrina's `output/branding/`), and "Prototype, not an official service";
- no NHS logo, name or NHS blue as branding, no Frutiger (its free licence covers NHS organisations in England only).

Technically: the Swiss design system ships Vue components, Tailwind config and CSS (released on GitHub, no npm package confirmed), and NHS.UK frontend (`nhsuk-frontend`) ships Nunjucks macros and CSS, with no official React components. The frontend as built is plain HTML, CSS and JavaScript (`frontend/`), which re-creates the few components it needs with the Swiss HTML structure. The NHS patterns are rebuilt on that markup; `nhsuk-frontend` CSS is not loaded, so the two styles never clash.

The A4 handout has its own print design (`pdf-design/README.md`): Swiss grid with a narrow label column, one typeface (Source Sans 3, OFL, served from `/handout-fonts`), one accent (petrol `#0b4f6c`, for "due" and the action only), 10.5 pt body, "Sie" form, no Swiss cross, federal identity, pharma logo or brand names except where transcribed from the booklet. The layout is fixed; if a block overflows, the text in the catalog is shortened, never the type.

## 7. Privacy

- No database, no accounts, no localStorage of patient data; closing the tab ends the visit.
- The backend handles each request in memory and keeps nothing afterwards. Logs hold method, path, status and duration only, never bodies (the path holds an upload session id, never its token); uvicorn's access log is configured accordingly. Every response is `Cache-Control: no-store`.
- Phone photos (team requirement: never usable elsewhere, fully deleted after the consultation): never on disk or in a log; on the server only until the laptop fetched them (read once), and never longer than about 15 min 30 s after the QR code was created (15-minute TTL plus the 30 s sweep, which runs even when no request comes in). Stopping the server drops every session. Each link is single-session with a 256-bit secret. Python frees but does not overwrite released memory: stop the server and the tunnel after a demo.
- Health answers travel only between the browser and our backend, over HTTPS. Page images are the only data that leave our system, and only to the vision model. In production: a provider agreement with zero data retention and Swiss/EU processing, or an on-premise model behind the same booklet reader. Backend hosted in Switzerland.
- Where the prototype does **not** meet the requirement yet: Anthropic keeps API inputs for a limited period unless there is a zero-data-retention agreement (not verified against current terms; the refusal fallback may re-run a request on another Claude model); Cloudflare decrypts tunnel traffic at its edge; an older iPhone that cannot decode a photo sends the original with its EXIF data; a photo lost on the way is not retried and no warning is shown.
- The tunnel address is public and the app has no login: anyone with it can send photos to be read on our API key. Use a separate key with a spending limit for demos and do not post the address.
- API key: in the environment or a git-ignored `.env` on the computer that runs the server; never in the frontend, git or Cloudflare (except as a Worker secret for Containers).
- Hackathon: fictional data pack only, until the retention question is settled.

## 8. Speed budget (to be measured on B1–B5)

| Step | Target |
|---|---|
| Photos attached → entries back (pages in parallel, overlapping the first form) | ≤ 15 s |
| Evaluate 8 vaccines with probing (server time) | < 50 ms |
| Follow-up click → updated questions and results (round trip) | < 150 ms |
| Submission → answer, booklet included | ≤ 30 s, hard limit 60 s |
| Phone photo uploaded → on the laptop → gone from the server (through the tunnel) | measured 0.7–0.9 s |

The reader now runs at high effort with a 120 s limit per page, chosen for accuracy; that limit is above the 60 s hard limit, and reading time at high effort has not been measured on B1–B5 yet. If reading is too slow: lower effort, split double pages into halves, or a faster model (team decision, measured first).

## 9. Testing

All with pytest, run before each commit (`cd backend && ../.venv/bin/python -m pytest`); no CI is set up yet.

- **Unit**: age boundaries (day before the 65th birthday), interval maths (29 February), each rule type.
- **Golden cases**: B1–B5 with expected results written by the team from the documents, plus about 20 edge cases (under 16, pregnant, GR follow-up doses only, NE shingles over 65, AR autoimmune, FR polio combination, RSV not reimbursed, unknown basic immunisation, no booklet, fever). Also one case per review fix: a gate on a vaccine with nothing due (B1 with fever: dT stays "nothing due"); a series in progress (B2: shingles dose 2 from 15.12.2026 → "not yet"); year-only dates (B2 1977, B3 1968, B4 1996); a patient-reported dose (B3 "lt. Pat." → only 2 documented dT doses); last dT dose before 16 (B5); "follow-up doses only" with a first dose (→ doctor) and with a later dose (B5 dT booster in VD → allowed). Starting table: design-review.md §5.1.
- **Rules per vaccine** (`test_rules.py`): one test per schedule rule in requirements §5.2 that B1–B5 do not pin down (flu season window, COVID-19 six months and season, TBE and dT intervals, shingles products, pneumococcal valency, meningococcal catch-up to 20, RSV never reimbursed), TBE dose 3 after a late dose 2, plus Show calculation for dT, TBE and shingles; and uncertain entries: both sides of an age-band birthday in a year-only date, an older decisive entry beyond the four combined.
- **Gates and cantons** (`test_gates_cantons.py`): give here only when every gate is no; gate levels; the 16th birthday; the 8 vaccines always listed, requested ones first; autoimmune excluded in AR, SG, ZH only; RSV not allowed in 15 cantons; pre-2027 reimbursement and old rows only warn; healthy-only cantons; the reference date never changes the legal regime.
- **Invariants** (property tests): nothing due never gives doctor, postpone or I don't know; under 16 always gives doctor; a T-only dose counts toward dT; every `dont-know` result names what decides it, in all four languages.
- **Booklet normaliser**: an uncertain date or dose number is left empty and flagged, never used as candidates.
- **Upload sessions** (`test_upload.py`): full phone flow and delete; read once (second fetch → 410); the sweep expires a session with no request; shutdown drops all sessions; expiry; wrong token, type and limits; QR code; phone page.
- **Handout** (`test_handout.py`): B1 on 05.12.2026 has the reference's pages, sections and order; French texts; the API returns the page count; the template contains no words; all four label files have the same keys; a handout without a language is refused; in every language, no demo handout has a sentence from another language, and official titles and booklet entries are unchanged.
- **Paper questionnaire** (`test_intake.py`): only certain, valid readings are filled in; doubtful and blank fields are listed; the schema has no name field.
- **Speed** (`test_speed.py`): evaluating 8 vaccines with probing stays under 50 ms (median, every follow-up still open).
- **Frontend** (`test_frontend.py`): every message key the screens use exists in all four languages; the scripts parse.
- **.env loader** (`test_envfile.py`).
- **Citations**: every quote found in its PDF; every fired rule has a citation.
- **Languages**: the engine has no language input; a test renders every reason code in DE and FR.
- **Booklet reader eval**: hand-labelled B1–B5 entries; measure exact-match rate and "uncertain instead of wrong" rate. A confidently wrong date is the failure that counts.
- **API contract**: `test_api.py` calls the endpoints; the same decision in every language; responses are not cached; the access log holds no personal data; oversized photos are refused; the plain-JavaScript frontend has no generated types.

## 10. Repository layout

```
Data/                         data pack (unchanged)
knowledge/                    see §3
backend/
  pyproject.toml
  navigator/
    engine/                   models, age, intervals, rule types, pipeline, probe (no web imports)
    booklet/                  model call, prompt, schema, normaliser
    render/                   message catalogs → text, open items, patient explainer;
                              handout.py (case → handout data), pdfdesign.py (loads pdf-design/render.py by path)
    knowledge/                compile, verify citations, load bundle
    upload.py                 phone upload sessions (memory only, read once, 15 min, 30 s sweep)
    envfile.py                reads .env into the environment
    api.py                    FastAPI app, serves the frontend, phone page and handout fonts
  tests/                      unit, golden (B1–B5 + edge cases as YAML), citations, i18n, booklet, upload, handout
frontend/                     plain HTML/CSS/JS: index.html + app.js (pharmacist), m.html + m.js (phone)
pdf-design/                   A4 handout: templates/impfstatus.html.j2, render.py, labels/<lang>.json (the template's words),
                              fonts (OFL), sample case, reference PDF
feedback/                     Pharmacy Field Feedback page for pharmacy visits: runs as a claude.ai artifact, not served
                              by the app; empty template only, collected answers and recordings never go in git
docs/                         explainer pages, phone-upload-and-tunnel.md (details and decision log)
Dockerfile                    python:3.11-slim, one uvicorn worker on 8080
wrangler.jsonc, deploy/       Cloudflare Containers: a Worker forwarding to one container (prepared, not deployed)
.env.example                  ANTHROPIC_API_KEY, optional PUBLIC_BASE_URL
```

## 11. Build order

Four workstreams can start at once: **K** knowledge coding (the biggest manual job), **E** engine (Python), **B** booklet reader (Python), **U** frontend and explainer (planned in React; built in plain JavaScript).

0. Skeleton: FastAPI app with `/api/meta`, Vite frontend, generated types, one container. (E, U, first hour)
1. Vertical slice: dT and TBE end to end (rules + citations + engine + results row + Show calculation) with golden tests. (K, E, U)
2. Booklet reader on B1–B5 with the review list. (B, from hour 0)
3. The other six vaccines as data rows; canton conditions; OKP. (K, E)
4. Probing, live follow-up screen, "I don't know" paths. (E, U)
5. Patient explainer DE/FR and print; then EN/IT. (U)
6. Demo script on B1–B5, timing check, warnings pass.

## 12. Open questions added by this design

- Frontend: settled by the build. It is plain HTML, CSS and JavaScript served by FastAPI, not React + Vite as first assumed.
- Anthropic data retention: a zero-data-retention agreement, or another way to read booklets, before any real booklet is photographed (docs/phone-upload-and-tunnel.md D12).
- Access protection for the public address (login or Cloudflare Access) for anything beyond a demo; the quick tunnel's address changes at every start.
- Hosting beyond the demo: on-premise per pharmacy (pharmacy Wi-Fi or a named tunnel) or a central Swiss/EU server; either needs data processing agreements. "Backend hosted in Switzerland" (§7) is not met by the tunnel or Cloudflare Containers.
- Phone photos: warn when one is lost on the way (needs texts in four languages and a bundle rebuild); decide whether the older-iOS fallback may send EXIF data or should refuse; test on real iOS and Android phones.
- Reader: measure reading time at high effort on B1–B5 against the 60 s limit; `reader_configured()` reports "not configured" after a plain `ant auth login` although the SDK would find the credentials.
- Knowledge bundle: `test_bundle_is_current` fails until `python -m navigator.knowledge.compile` is run (it changes the rules data, so the team decides).
- §6.1 values not yet checked in the Swiss Storybook: breakpoints, spacing scale, status (success/warning/error) colours, and whether it states an accessibility level (eCH-0059). Read them before building the first screen.
- dT, last dose given before age 16 (B5: at 11): the design proposes the next booster at age 25 (D01 p.14). Confirm.
- Patient-reported and transcribed doses (B3 "lt. Pat.", B2 "recopié"): do they count toward basic immunisation? Until answered they don't; they are shown, and the basic-immunisation question is asked (D01 p.21: undocumented earlier doses → antibody check or treat as unvaccinated).
- "Follow-up doses only" cantons (GR, VD): is every later dose, boosters included, a follow-up dose, so that only a person's first dose of the vaccine needs a doctor? The design assumes yes.
- Booklet asked first (§6 step 1): reading still waits for the date of birth, now asked below the booklet ("Reading starts once the date of birth is entered"). Decide whether to read without the date of birth and resolve two-digit years later (design-review.md, filter century candidates in `/api/evaluate`), or keep the wait.
- The full list of decisions still open is in design-review.md §7.
- Cantons whose condition is "healthy persons" or "without particular risk" (BE, FR, GL, GR, LU, NE…): may the pharmacy vaccinate a person whose recommendation comes from a chronic disease? Until answered, the engine adds a warning.
- Dose plan (§4): the 10-year horizon and the facts that count as "no" on later dates (fever, injury, recent COVID-19) are coded decisions (05.12.2026). The plan assumes each dose is given on its first possible date; a later date shifts the doses after it, which the next visit's evaluation recomputes.
- TBE dose 3 (D01 p.22: "0, 1 und 6–12 Monate", the interval between dose 2 and 3 "gemäss Zulassung"): the engine gives dose 3 at the later of dose 1 + 6 months and dose 2 + 5 months, the gap the D01 timetable leaves. The product licences are not among our sources, so a vaccine whose licence asks a longer gap after dose 2 is not modelled. Add the licences as a source, or confirm the rule.
- OKP for a combination product given partly for a non-covered reason (e.g. dTpa where the pertussis part protects an infant): return "unknown, check D02 §4.1–4.2" until clarified.
