---
name: element-append-null
description: "Mistake: DOM Element.append(null) inserts the text \"null\"; filter empty parts first (the h() helper already skips them)"
metadata:
  type: feedback
---

On 2026-12-05 the COVID-19 calculation panel showed the word "null": `box.append(a, cond ? b : null)` was called on a DOM element directly. `Element.append` turns null into the text "null"; only our `h()` helper in `frontend/app.js` skips null/false children.

**Why:** it slipped past the tests and only showed in the browser.
**How to apply:** when appending optional parts to an existing element, use `el.append(...[parts].filter(Boolean))` or build them with `h()`; search panels for "null"/"undefined" in browser checks.
