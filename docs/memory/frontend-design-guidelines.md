---
name: frontend-design-guidelines
description: CrepeCS frontend follows the Swiss design system (look) and the NHS service manual (interaction/content patterns); no official logos; details in design.md §6.1
metadata:
  type: project
---

On 2026-12-05 Giulio decided the frontend must follow https://service-manual.nhs.uk and https://github.com/swiss/designsystem. Claude wrote design.md §6.1:
- Swiss design system for the look: Noto Sans, text #1f2937, primary red #d8232a (+ 50–900 scale), its table/badge/accordion/header/form markup. Its components are Vue; the React app uses its CSS/Tailwind build and re-creates components in React.
- NHS service manual for patterns and wording: question pages with Yes / No / "or" / I don't know radios, check answers summary list, error summary, warning callout (max 2/page), non-urgent care card for "doctor needed", plain language, WCAG 2.2 AA. nhsuk-frontend CSS is not loaded.
- Grouped first form kept (not one question per page) for speed.
- Never use the Swiss federal logo/coat of arms/favicon (excluded from its MIT licence), the NHS logo/name/blue, or Frutiger; header shows "Prototype, not an official service".

**Why:** user decision; Swiss pharmacists know the federal look, NHS has the clinical-form patterns the Swiss system lacks.

**How to apply:** build screens per design.md §6.1; the open items (Swiss breakpoints, spacing, status colours, eCH-0059) are in design.md §12. Related: [[system-design-proposal]].
