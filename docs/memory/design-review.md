---
name: design-review
description: "design.md was reviewed on 2026-12-05; findings in design-review.md (sound architecture, data-model gaps F1–F6 block correct answers on booklets B1–B5)"
metadata:
  type: project
---

On 2026-12-05 Giulio asked for a senior-engineer review of [[system-design-proposal]]. Claude wrote it to `design-review.md` in the repo root (same place as design.md and requirements.md), not as an artifact, and did not edit design.md.

Verdict: architecture sound; fix before coding rules — F1 verdict "worst of" sends nothing-due vaccines to the doctor, F2 no "not yet" state (B2 Shingrix dose 2 from 15.12.2026), F3 no year-only dates (B2/B3/B4), F4 no documented vs patient-reported dose flag (B3 "lt. Pat."), F5 dT last dose before 16 is booklet B5, F6 no "first dose" concept for "follow-up doses only" cantons. F7: the specified quote check fails on the design's own D01 p.14 quote ("16– 24" in the PDF text).

Decision 2026-12-05: Giulio approved applying fixes F1–F6 to design.md; done the same day (two-step verdict, series-in-progress / not-yet, PartialDate, Dose.provenance, dT band age_to 15 → next at 25, dose_kind first/follow-up). Where a fix rests on an open decision (dT before 16, reported doses count?, booster = follow-up dose?) design.md applies the proposed answer and lists it in its §12. Local explainer sources in docs/ were updated to match and both public artifacts were republished on 2026-12-05 with Giulio's approval. F7–F13 not applied.

Section 7 of the review lists 7 decisions the team/mentors must take; none were taken yet as of 2026-12-05. Hackathon runs 4–6 Dec 2026 (README.pdf).

**Why:** user request; keeping the review beside design.md lets the team see it in the repo.

**How to apply:** when the team decides one of the section-7 questions or changes design.md, update design.md, the review status and [[system-design-proposal]] together; respect [[legal-regime-2027]].
