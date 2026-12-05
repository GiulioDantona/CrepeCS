# Shared project memory

Committed project memories for coding agents (Claude Code, Codex), shared by the team; rules in AGENTS.md. One fact per file; one line per file here. Personal memories (machine setup, own preferences) stay in each person's local agent memory. See [shared-memory-in-repo.md](shared-memory-in-repo.md).

- [Shared memory in repo](shared-memory-in-repo.md) — project memories live here in docs/memory/; personal ones stay local; shared rules in AGENTS.md
- [Legal regime 2027](legal-regime-2027.md) — app always applies 2027 rules; reference date is separate
- [System design](system-design-proposal.md) — FastAPI backend (stateless except in-memory phone upload sessions, 1 worker), rules engine, quoted YAML bundle, LLM only reads booklets, plain-JS frontend
- [Design review](design-review.md) — design.md reviewed 2026-12-05; F1–F6 applied to design.md, 7 decisions still open
- [Frontend design guidelines](frontend-design-guidelines.md) — Swiss design system look + NHS service manual patterns, no official logos (design.md §6.1)
- [Reinstall after pull](reinstall-after-pull.md) — new backend deps (and the pinned pypdf) need pip install -e ./backend
- [PDF reader pinned](pdf-reader-pinned.md) — mistake: the quote check used whatever PDF reader a machine had, so bundles differed; always pinned pypdf
- [tr deletes bytes](tr-deletes-bytes.md) — mistake: never strip Unicode chars with tr; use Python
- [Check main before commit](check-main-before-commit.md) — mistake: other sessions commit in parallel; write commit messages from git diff --cached, not memory
- [Front-end refinement decisions](frontend-refinement-decisions.md) — palette only, red/dark/grey, follow-ups stay in place, WHY panel, questionnaire reader
- [Element.append(null)](element-append-null.md) — mistake: DOM append prints "null"; filter optional parts
- [Locked columns squeeze expanders](locked-columns-squeeze-expanders.md) — mistake: open long content in a full-width row, not a narrow cell
- [Paper intake form](paper-intake-form.md) — why the one-page pen questionnaire looks and asks the way it does (Sabrina Baloul feedback applied); print from the header; QR poster removed
- [No auto-translate on multilingual pages](multilingual-pages-notranslate.md) — mistake: browser translation overrode the form's language switch; use translate="no" + meta google
- [Don't swap tunnel mid-test](dont-swap-tunnel-mid-test.md) — mistake: one quick tunnel only; never stop it or reload the demo page while someone tests
- [Official texts never translated](official-texts-never-translated.md) — Marek's rule: quotes, official lists, document titles stay word for word (translate="no"); other languages only from official versions
- [Handout in one language](handout-one-language.md) — PDF words: content from the catalog, template words from pdf-design/labels/<lang>.json; template holds no text
- [Pharmacy field feedback](pharmacy-field-feedback.md) — feedback/index.html: interview form for pharmacies (artifact page); collected answers with names/emails never go in git
- [Quick tunnel dies on network change](quick-tunnel-dies-on-network-change.md) — mistake: hotspot → Wi-Fi deletes the quick tunnel ("Tunnel not found"); restart cloudflared, new address
