---
name: system-design-proposal
description: "CrepeCS architecture in design.md: Python FastAPI backend (stateless except phone upload sessions, one worker), YAML knowledge bundle with verified quotes, vision model only reads booklets, plain-JS frontend, server-rendered A4 handout"
metadata:
  type: project
---

On 2026-12-05 Claude proposed the system design in `design.md`. The same day Giulio chose a **Python backend** (instead of the proposed TypeScript-in-the-browser engine). Frontend: React + Vite + TypeScript is assumed, with types generated from FastAPI's OpenAPI schema; Jinja + HTMX is listed as the alternative in design.md §12.

Key choices:
- Rules engine is a pure Python package (pydantic v2, no FastAPI imports) behind a stateless FastAPI backend: `/api/evaluate` (case + ui_lang), `/api/read-booklet`, `/api/explainer`, `/api/meta`. Each request carries the whole case; the follow-up screen re-posts on every click (< 150 ms round trip).
- Knowledge bundle: hand-written YAML per vaccine + citations.yaml with exact quotes, plus tables compiled from the xlsx files with openpyxl; the build fails if a quote is not found in its PDF text, if canton rows ≠ 208, or a golden case changes (pytest).
- Follow-up questions by probing: an unanswered fact is asked only if evaluating it as yes vs no changes the result; one live follow-up screen instead of rounds.
- Verdict in two steps (revised 2026-12-05, review fix F1): no dose due now → nothing-due or not-yet; only for a dose due now, worst of gates, status and canton. Under 16 → doctor always. Insurance (OKP) is shown beside it and never blocks a dose. See [[design-review]].
- Booklet reader: claude-opus-5-5 via the Anthropic Python SDK with structured output, one request per photo in parallel, verbatim transcription, no name/stamp fields; a deterministic Python normaliser maps dates and brands; pharmacist confirms.
- Engine returns codes only; a backend renderer writes DE/FR/EN/IT text and the patient explainer from templates (no LLM at runtime). PDF via print stylesheet, .ics in the browser. Nothing stored, logs never hold bodies.

Update 2026-12-05 (user asked to bring design.md in line with pull 774bd2c→79d75e8): the backend is no longer fully stateless (phone upload sessions in memory, read once, 15 min, so ONE uvicorn worker); the A4 handout is rendered server-side from `pdf-design/` via `/api/handout` and printed by the browser; the reader runs at high effort and leaves uncertain dates/doses empty; the frontend is plain HTML/JS, not React (design.md §2, §10, §12 now say so). Demo hosting: Cloudflare quick tunnel; Containers prepared only.

**Why:** requirements demand explicit traceable rules, sources for every answer, 30-second answers, DE/FR parity and no storage ([[legal-regime-2027]] also applies). Python backend: Giulio's decision, 2026-12-05.

**How to apply:** build against design.md; if the team changes a choice, update this memory and design.md together. Explainer page sources: `docs/system-design.html`, `docs/counter-visit.html` (Giulio publishes them as artifacts; keep them in step with design.md).
