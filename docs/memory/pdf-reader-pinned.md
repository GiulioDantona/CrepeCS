---
name: pdf-reader-pinned
description: "Mistake: the knowledge compiler checked quotes with whatever PDF reader a machine had (pdftotext, else pypdf), so bundles and test_bundle_is_current differed by machine; now always pinned pypdf"
metadata:
  type: project
---

Until 2026-12-05 `navigator/knowledge/verify.py` used poppler's `pdftotext` when installed and pypdf otherwise. Readers order multi-column pages and tables differently: on Giulio's Mac (pdftotext 26.11) the D01 p.21 quote "…muss nicht wieder von vorne begonnen werden." was split around Table 4 and reported missing, while 13 quotes marked `verified: manual` were found automatically. Because `verified` is part of the hashed bundle, `knowledge_version` differed by machine and `test_bundle_is_current` was treated as a "known failure" in AGENTS.md.

Giulio decided on 2026-12-05: always pypdf, pinned (`pypdf==7.2.0` in `backend/pyproject.toml`), and the bundle was rebuilt (2027.1-25106487c155). Only `verified` fields and message texts already removed from the catalogs (QR poster; handout labels moved to pdf-design/labels by Marek) changed; no rule changed.

**Why:** a check whose result goes into the bundle must give the same answer on every machine, or the test can never be trusted.
**How to apply:** never add a reader that depends on what is installed on the machine; when changing the pypdf pin, rebuild the bundle in the same commit. Related: [[reinstall-after-pull]].
