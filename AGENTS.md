# CrepeCS – The Trusted Vaccine Navigator

Rules for every coding agent on this repo. Claude Code is the team's main agent and reads this file through `CLAUDE.md`; Codex reads it directly. Change shared rules here, not in `CLAUDE.md`, so both agents behave the same way.

START Hack 2026 (GSK case). A counter assistant for Swiss pharmacies: it reads a vaccination booklet, asks only the questions that matter, and says for 8 vaccines whether the pharmacy may vaccinate today, with the rule, source quote and calculation behind each answer. Fictional data only; nothing is stored. Full run and deploy guide: `README.md`.

## Sources of truth

- `requirements.md` – what we build. This is the primary goal.
- `design.md` – how we build it. Follow it. `design-review.md` (repo root) is the review of it.
- If the design can't meet a requirement, requirements win: say so and update `design.md` (open decisions go in its §12). Don't quietly drift from it in code.
- Keep the docs in step with the code. Every change to the design or the system (architecture, data flow, endpoints, privacy, storage, a product rule) updates the docs it affects in the same commit. That means `requirements.md` if what we build changes, `design.md`, and the explainer pages in `docs/` (`system-design.html`, `counter-visit.html`, `frontend-backend.html`, `phone-upload-and-tunnel.md`). For run or deploy changes, it also means `README.md`. If you leave a doc out, name it in the commit message. Some explainer pages are also published as claude.ai artifacts; only their owner republishes those.
- If a memory disagrees with `requirements.md` or `design.md`, ask which one is current.

## Layout

- `backend/navigator/` – rules engine (`engine/`), booklet reader (`booklet/`), explainer texts (`render/`), knowledge compiler (`knowledge/`), FastAPI app (`api.py`); tests in `backend/tests/`
- `frontend/` – pharmacist screens, plain HTML/CSS/JS served by the backend
- `knowledge/` – hand-written rules YAML and the compiled `knowledge.bundle.json`
- `pdf-design/` – A4 handout template; `deploy/`, `Dockerfile`, `wrangler.jsonc` – Cloudflare hosting
- `docs/` – explainer pages and notes; `docs/memory/` – shared agent memories

## Commands

macOS paths shown; on Windows use `.venv\Scripts\python.exe`.

- After a pull that changes `backend/pyproject.toml`: `.venv/bin/python -m pip install -e "./backend[dev]"`. Editable installs pick up new code, not new dependencies.
- Run the site: `.venv/bin/python -m uvicorn navigator.api:app --app-dir backend --port 8000 --no-access-log`. Always **one** worker: phone-upload sessions live in server memory.
- Tests: `cd backend && ../.venv/bin/python -m pytest`. All should pass. If `test_bundle_is_current` fails, a knowledge source changed without a rebuild, or your pypdf is not the pinned version (reinstall the backend); see `docs/memory/pdf-reader-pinned.md`.
- Rebuild the knowledge bundle (`cd backend && ../.venv/bin/python -m navigator.knowledge.compile`) only when the team asks. It changes the rules data.

## Working rules

- Teammates and other agent sessions commit to `main` at the same time. Before committing, run `git status` and `git log --oneline -3`, and write the message from `git diff --cached --stat`, not from what you remember editing.
- Every bug fix or small UI change gets an entry in `docs/bugfixes.md` in the same commit: problem, cause, fix (files and functions), who asked, how it was checked (Marek, 05.12.2026).
- Don't read `TODO.txt` or act on it. Exclude it from searches (`grep --exclude=TODO.txt`, `rg -g '!TODO.txt'`).

## Memory

Shared memories live in `docs/memory/`, indexed by `docs/memory/MEMORY.md`. Read that index at the start of a task and open the memories that relate to it (Claude Code loads the index automatically).

Save a memory for decisions (with the reason and who made it), constraints, and mistakes worth not repeating. Skip what the code, `design.md` or git history already records.

- Project memories go in `docs/memory/<slug>.md` (committed, shared by the team), with frontmatter `name`, `description`, `metadata.type` (user, feedback, project or reference), plus one line in `docs/memory/MEMORY.md`.
- Personal facts (your machine setup, your own workflow preferences, artifacts you own) stay out of the repo: in Claude Code's local auto-memory, or in `~/.codex/AGENTS.md` for Codex.
- Name who decided something. More than one person works on this repo, so never write "the user".
- Before adding a memory, check `docs/memory/` for one that covers it and update that instead. If two memories disagree, ask.
