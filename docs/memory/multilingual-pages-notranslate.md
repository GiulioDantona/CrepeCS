---
name: multilingual-pages-notranslate
description: Lesson - pages that switch language themselves must block browser auto-translation
metadata:
  type: feedback
---

The paper intake form (frontend/intake-form.html) showed in Italian whatever language was chosen. The likeliest cause: Alex210604's browser is set to Italian and auto-translates the page. Fixed on 2026-12-05 by adding `translate="no"` on `<html>` and `<meta name="google" content="notranslate">`. The fix first existed only in Alex210604's local, untracked copy, so the version merged into main lacked it; it was restored on main in commit 7c9079b.

**Why:** a page with its own DE/FR/IT/EN switch must print the language the pharmacist picked; browser translation silently overrides it.
**How to apply:** put both notranslate markers in every page or handout that has its own language choice (forms, the QR poster `intake-qr.html`, patient explainer, PDF templates). Related: [[paper-intake-form]]
