# CrepeCS – The Trusted Vaccine Navigator

Our project for START Hack 2026 (GSK case). A counter assistant for Swiss pharmacies: it reads a
vaccination booklet, asks only the questions that matter, and says for 8 vaccines whether the
pharmacy may vaccinate today, with the rule, the source quote and the calculation behind each answer.
Prototype on fictional data only; nothing is stored.

- `requirements.md`, `design.md`, `design-review.md` – what we build and how
- `knowledge/` – hand-written rules data (citations with exact quotes, brands, canton flags, risk lists, message catalogs DE/FR/EN/IT) and the compiled `knowledge.bundle.json`
- `backend/navigator/` – rules engine (`engine/`), booklet reader (`booklet/`), text and patient explainer (`render/`), knowledge compiler (`knowledge/`), FastAPI app (`api.py`)
- `frontend/` – the pharmacist screens (plain HTML/CSS/JS, served by the backend)
- `pdf-design/` – the A4 handout template the backend fills (`render.py`, `templates/`, `fonts/`)

## Run it

Python 3.11 or later.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e "backend[dev]"
.venv\Scripts\python.exe -m uvicorn navigator.api:app --app-dir backend --port 8000 --no-access-log
```

Open http://localhost:8000 and choose "Use a demo booklet" to try B1–B5 without a camera.
Set the reference date in Settings to 05.12.2026 to match the golden tests.

Reading real booklet photos uses Claude Fable (`claude-fable-5-2`, high effort; branch `reader-fable`, to compare with Claude Opus 5.5 on `main`). Put your API key in a
`.env` file in the project folder (copy `.env.example`; `.env` is git-ignored), or set
`ANTHROPIC_API_KEY` in the environment, then restart the server. The server log says
"booklet reader: Claude configured" when the key was found. A `.env` in the main checkout also
serves its git worktrees. Without credentials the page offers manual entry and the demo booklets.

Accuracy rule: Claude marks every date and dose number it is not highly sure of (about 95 %).
Such a value is never guessed or filled from "possible readings": it stays empty, the review list
says "Datum eintragen" with what was read, and the pharmacist checks the booklet and enters it.

### Run it with uv (macOS)

From the project folder. Create `.venv` once (skip this if it exists; to replace a broken one,
close any Finder window showing it and `rm -rf .venv` first):

```bash
uv venv --python 3.11
```

Install, and again after a pull that changes `backend/pyproject.toml`, then start the site:

```bash
uv pip install -e "./backend[dev]"
uv run --no-project uvicorn navigator.api:app --app-dir backend --port 8000 --no-access-log
```

Tests: `cd backend && uv run --no-project pytest`. `--no-project` makes uv use `.venv` as it is;
the `pyproject.toml` sits in `backend/`, and `uv run --project backend` would create a second
`backend/.venv` and a `uv.lock`.

## Phone upload and deployment

Run **one** worker. The QR phone upload keeps its photos in the server's memory only, so every
request must reach the same process. Each photo is dropped as soon as the desktop has fetched it
(read once); a session and anything not fetched yet is deleted after the hand-over or after
15 minutes, checked every 30 seconds even when no request comes in. Stopping the server drops all.

The phone needs a public HTTPS address: `localhost` only exists on the computer. The QR code is
built from the address the desktop used to open the app, or from `PUBLIC_BASE_URL` if set.

Details, measured numbers, privacy limits and a decision log (who decided what):
[`docs/phone-upload-and-tunnel.md`](docs/phone-upload-and-tunnel.md).

### Cloudflare Tunnel (demo, free)

The address works for anyone who has it (other laptops, phones, mobile data), as long as the
computer running the server and `cloudflared` stays on. The app has no login: do not post the
address publicly. Through the quick tunnel, Cloudflare holds back the live update stream; the
page notices this after 4 seconds and checks for phone photos every 1.5 seconds instead.

The booklet reader's API key stays on the computer that runs the server, not in Cloudflare: in a
git-ignored `.env` file in the project folder, or as `ANTHROPIC_API_KEY` in the terminal that
starts uvicorn (see "Run it").

macOS: `brew install cloudflared`, then in two terminals (from the repository root):

```bash
.venv/bin/python -m uvicorn navigator.api:app --app-dir backend --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips="*" --no-access-log
```

```bash
cloudflared tunnel --url http://localhost:8000
```

Windows: install once with `winget install --id Cloudflare.cloudflared`. Then, in two terminals:

```powershell
.venv\Scripts\python.exe -m uvicorn navigator.api:app --app-dir backend --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips="*" --no-access-log
```

```powershell
cloudflared tunnel --url http://localhost:8000
```

cloudflared prints an address like `https://<random-words>.trycloudflare.com`. Open that address
on the desktop too (not localhost), so the QR code points to it. The phone then works on mobile
data; it does not need the pharmacy Wi-Fi. `--proxy-headers` lets the app see `https` behind the
tunnel. If the QR code still shows localhost, stop uvicorn, set
`$env:PUBLIC_BASE_URL = "https://<random-words>.trycloudflare.com"` and start it again.

The quick-tunnel address changes at every start. For a stable address, put a domain on Cloudflare
and use a named tunnel:

```powershell
cloudflared tunnel login
cloudflared tunnel create navigator
cloudflared tunnel route dns navigator navigator.example.ch
cloudflared tunnel run --url http://localhost:8000 navigator
```

### Cloudflare Containers (hosted)

The backend is Python with in-memory sessions, so plain Cloudflare Workers would need a rewrite.
Cloudflare Containers run the same app instead (Workers Paid plan):

- `Dockerfile`: python:3.11-slim, `pip install ./backend`, uvicorn on port 8080 with one worker.
- `wrangler.jsonc` + `deploy/cloudflare/worker.js`: a small Worker that forwards every request to
  a single container instance (`max_instances: 1`, one fixed instance name), so all requests share
  the upload sessions. `ANTHROPIC_API_KEY` is a Worker secret passed to the container.

```powershell
npm install
npx wrangler secret put ANTHROPIC_API_KEY
npx wrangler deploy
```

The Worker's `*.workers.dev` address is HTTPS, so the QR flow works there without a tunnel.

### PDF handout

"Print or save as PDF" ("Drucken oder als PDF speichern") in the patient explainer opens the A4 handout (`pdf-design/` template) in a new tab
and opens the print dialog: choose "Save as PDF". No Chromium is needed on the server. The sender
(pharmacy name, address, phone, website, advisor) is set in Settings. With `pip install playwright`
and `playwright install chromium`, `POST /api/handout.pdf` returns the PDF directly; `CHROME_PATH`
selects another Chrome.

## Test and rebuild the rules

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest
..\.venv\Scripts\python.exe -m navigator.knowledge.compile
```

The compiler checks every quote against its PDF page (always with pypdf, pinned in `backend/pyproject.toml`, so every machine builds the same bundle),
the 26 × 8 cantonal rows against the Overview sheet, and that DE and FR have every message code.
