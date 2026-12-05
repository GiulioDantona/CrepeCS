---
name: locked-columns-squeeze-expanders
description: "Mistake: after locking table column widths, an expander inside a narrow cell (the official risk list) was squeezed and cut off; open long content in a full-width row instead"
metadata:
  type: feedback
---

On 2026-12-05 Alex210604 reported "Show the official list" as broken in the follow-up questions. Cause: the follow-up table locks its column widths (`table-layout: fixed`, see [[frontend-refinement-decisions]]), and the list was a `<details>` inside the narrow last column (~107 px), so it was cut off and made the row very tall. Fixed by opening the list in its own `colspan` row under the question.

**Why:** the width lock was tested for moving buttons, not for content that opens inside a cell.
**How to apply:** in a fixed-layout table, open long content in a full-width row; in a sideways-scrolling table wrapper, make it `position: sticky; left: 0` and size it with a container query; check every expander in the browser at desktop and phone width.
