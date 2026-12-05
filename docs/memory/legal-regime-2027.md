---
name: legal-regime-2027
description: CrepeCS PointVaccin always applies the 2027 rules; the reference date is separate and configurable
metadata:
  type: project
---

PointVaccin (START Hack, GSK case "The Trusted Vaccine Navigator") is meant for use from 1 January 2027. It always applies the rules in force from that date (KLV Art. 12a, version 01.01.2027) and never the pre-2027 rules. The "today" used for due-date calculations is separate: it defaults to the current date and can be overridden for demos (the data pack booklets assume 05.12.2026).

**Why:** user decision on 2026-12-04, after the review found a conflict between the data pack's "today" (05.12.2026) and the 2027 start of the rules.

**How to apply:** never write rules that branch on pre-2027 law; show pre-2027 cantonal statements about reimbursement (GE, TI) as warnings only.
