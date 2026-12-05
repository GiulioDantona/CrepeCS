---
name: official-texts-never-translated
description: "Rule (Marek): official government documents are never translated — quotes, official lists, document titles stay word for word; other languages only from official versions"
metadata:
  type: project
---

On 2026-12-05 Marek ruled that content from official documents (BAG, EKIF, KLV, cantons, pharmaSuisse) must never be translated: not by us, not by a model, not by the browser. The team will probably upload the official versions in the other languages later; until then the original wording is shown.

What this covers today:
- Citation quotes (`knowledge/citations.yaml`, original language) shown in the app's source panels.
- The official risk-condition lists (`knowledge/risk-conditions.yaml`, original German).
- Document titles in source lists (app and PDF handout).
- Booklet entries as read (a transcription, also kept word for word).

How it is enforced: these elements carry `translate="no"` in `frontend/app.js` (risk list, quote, source line) and in `pdf-design/templates/impfstatus.html.j2` (source list, booklet entry cell). `test_official_texts_are_never_translated` checks the PDF in all four languages.

**Why:** an official text is the legal basis of a decision; a translation of it is no longer the source we cite.

**How to apply:** never add a translation of an official text to `knowledge/messages/` or anywhere else. Our own explanations (explainer.v.*, handout answers) are the team's summaries and are translated; they point to the original quote. When official FR/IT versions are added, show them as separate sources with their own language, and replace the hard-coded `lang: "de"` on quotes and lists in `frontend/app.js` with the document's language. See [[handout-one-language]].
