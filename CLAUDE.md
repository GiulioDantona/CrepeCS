# CrepeCS – The Trusted Vaccine Navigator

START Hack 2026 (GSK case). A counter assistant for Swiss pharmacies: it reads a vaccination booklet, asks only the questions that matter, and says for 8 vaccines whether the pharmacy may vaccinate today, with the rule, source quote and calculation behind each answer. Fictional data only; nothing is stored. Full run and deploy guide: `README.md`.

## Sources of truth

- `requirements.md` – what we build. This is the primary goal.
- `design.md` – how we build it. Follow it. `design-review.md` (repo root) is the review of it.
- If the design can't meet a requirement, requirements win: say so and update `design.md` (open decisions go in its §12). Don't quietly drift from it in code.
- If a memory disagrees with `requirements.md` or `design.md`, ask which one is current.

## Layout

- `backend/navigator/` – rules engine (`engine/`), booklet reader (`booklet/`), explainer texts (`render/`), knowledge compiler (`knowledge/`), FastAPI app (`api.py`); tests in `backend/tests/`
- `frontend/` – pharmacist screens, plain HTML/CSS/JS served by the backend
- `knowledge/` – hand-written rules YAML and the compiled `knowledge.bundle.json`
- `pdf-design/` – A4 handout template; `deploy/`, `Dockerfile`, `wrangler.jsonc` – Cloudflare hosting
- `docs/` – explainer pages and notes; `docs/memory/` – shared Claude memories

## Commands

macOS paths shown; on Windows use `.venv\Scripts\python.exe`.

- After a pull that changes `backend/pyproject.toml`: `.venv/bin/python -m pip install -e "./backend[dev]"`. Editable installs pick up new code, not new dependencies.
- Run the site: the `navigator` entry in `.claude/launch.json` (port 8000). Always **one** worker: phone-upload sessions live in server memory.
- Tests: `cd backend && ../.venv/bin/python -m pytest`. `test_bundle_is_current` is a known failure: don't fix it by recompiling.
- Rebuild the knowledge bundle (`cd backend && ../.venv/bin/python -m navigator.knowledge.compile`) only when the team asks. It changes the rules data.

## Working rules

- Teammates and other Claude sessions commit to `main` at the same time. Before committing, run `git status` and `git log --oneline -3`, and write the message from `git diff --cached --stat`, not from what you remember editing.
- Don't read `TODO.txt` or act on it. Exclude it from searches (`grep --exclude=TODO.txt`).

## Memory

Save a memory for decisions (with the reason and who made it), constraints, and mistakes worth not repeating. Skip what the code, `design.md` or git history already records.

- Project memories go in `docs/memory/<slug>.md` (committed, shared by the team), with frontmatter `name`, `description`, `metadata.type`, plus one line in `docs/memory/MEMORY.md`.
- Personal facts (your machine setup, your own workflow preferences, artifacts you own) stay in your local auto-memory.
- Name who decided something. More than one person works on this repo, so never write "the user".
- Before adding a memory, check `docs/memory/` for one that covers it and update that instead. If two memories disagree, ask.

@docs/memory/MEMORY.md
