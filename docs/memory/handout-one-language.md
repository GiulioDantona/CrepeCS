---
name: handout-one-language
description: "Decision: the A4 handout has two text sources, case content (message catalog) and the template's own words (pdf-design/labels/<lang>.json); document.lang picks both; the template holds no words"
metadata:
  type: project
---

On 2026-12-05 Marek reported that generated PDFs mixed languages (German section titles, English content) and asked for a structural fix, not a patch. Cause: `pdf-design/templates/impfstatus.html.j2` had ~20 German texts in its markup, and `pdf-design/render.py` built German status labels and lead sentences that the backend then overwrote afterwards.

Design (chosen by Claude in Marek's session):
- The case names its language in `document.lang` (set by `render/handout.py` from the one `Renderer`). Unknown or missing language raises; there is no fallback.
- Content texts come from the message catalog (`handout.*`, `explainer.*`), in that language.
- The template's own words (section titles, table heads, status labels, lead sentences, "page n of m") live in `pdf-design/labels/{de,fr,en,it}.json`, read by `render.py`. The template has no literal words, only `t("key")`. `handout.status.*` and `handout.lead.*` were removed from `knowledge/messages/*.json` so each text has one home.
- Tests in `backend/tests/test_handout.py` enforce this: no words in the template, identical label keys in all four files, and every demo booklet in every language has no sentence piece from another language.

**Why the labels are not in the message catalog:** the catalog is compiled into `knowledge.bundle.json`, and a rebuild on 2026-12-05 would also have pulled in 13 unreviewed citation changes (see AGENTS.md: rebuild only when the team asks).

**How to apply:** a new word on the handout goes into all four `pdf-design/labels/*.json` files and is used as `t("key")` in the template, never typed into the markup. Data stays as it is: source titles, booklet entries and the advisor title from Settings are not translated.
