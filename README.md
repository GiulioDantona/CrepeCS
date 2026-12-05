# CrepeCS – The Trusted Vaccine Navigator

Our project for START Hack 2026 (GSK case). A counter assistant for Swiss pharmacies: it reads a
vaccination booklet, asks only the questions that matter, and says for 8 vaccines whether the
pharmacy may vaccinate today, with the rule, the source quote and the calculation behind each answer.
Prototype on fictional data only; nothing is stored.

- `requirements.md`, `design.md`, `design-review.md` – what we build and how
- `knowledge/` – hand-written rules data (citations with exact quotes, brands, canton flags, risk lists, message catalogs DE/FR/EN/IT) and the compiled `knowledge.bundle.json`
- `backend/navigator/` – rules engine (`engine/`), booklet reader (`booklet/`), text and patient explainer (`render/`), knowledge compiler (`knowledge/`), FastAPI app (`api.py`)
- `frontend/` – the pharmacist screens (plain HTML/CSS/JS, served by the backend)

## Run it

Python 3.11 or later.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e "backend[dev]"
.venv\Scripts\python.exe -m uvicorn navigator.api:app --app-dir backend --port 8000 --no-access-log
```

Open http://localhost:8000 and choose "Use a demo booklet" to try B1–B5 without a camera.
Set the reference date in Settings to 05.12.2026 to match the golden tests.

Reading real booklet photos uses Claude (`claude-opus-5-5`). Sign in with `ant auth login` or set
`ANTHROPIC_API_KEY` before starting the server; without credentials the page offers manual entry
and the demo booklets.

## Test and rebuild the rules

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest
..\.venv\Scripts\python.exe -m navigator.knowledge.compile
```

The compiler checks every quote against its PDF page (pdftotext if installed, otherwise pypdf),
the 26 × 8 cantonal rows against the Overview sheet, and that DE and FR have every message code.
