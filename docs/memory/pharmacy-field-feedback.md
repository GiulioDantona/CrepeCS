---
name: pharmacy-field-feedback
description: "feedback/index.html (added by Marek): one-page form for talking to pharmacies — answers, notes, voice memos, contact, pilot interest, testimonial; runs as a claude.ai artifact; collected answers never go in git"
metadata:
  type: project
---

On 2026-12-05 Marek added `feedback/index.html`, a "Pharmacy Field Feedback" page used when talking to pharmacists about the prototype. One card per pharmacy: tap answers while they talk, notes by typing or voice, an attached voice memo (ask before recording), who you talked to (name, pharmacy, town/canton, email), "wants to pilot it", "send them an update", and a testimonial with consent to quote ("Dürfen wir Sie mit Namen und Apotheke zitieren?"). A "Collected" tab lists all cards (all / quotable) with copy and download.

It is a self-contained page that runs as a claude.ai artifact (`window.claude` runtime, browser storage); it is not served by the FastAPI app and does not use the product's design rules engine or catalogs.

**Why:** gather real pharmacy feedback and quotable testimonials for the pitch and the next iteration.

**How to apply:** the committed file is the empty template only. Collected feedback holds names, emails and recordings of real people: never commit exports, downloads or recordings to this repo. Note for whoever edits it next: its brand mark is a white cross on red, and [[frontend-design-guidelines]] says not to use the Swiss federal logo or coat of arms (the team has not decided whether that rule covers this internal tool).
