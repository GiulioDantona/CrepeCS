"""Dose plan: today's doses and the ones after, by replaying the same rules.

The rules answer one question per vaccine: what is due today, or when is the next dose.
The plan asks that question again and again: it treats each planned dose as given on
its date, evaluates the vaccine on that date with the very same pipeline, and takes
the next date the rules return. So the plan can never disagree with today's verdict,
and no schedule is written twice (design.md §4, Dose plan).

- A vaccine is planned only if today's result is clear: due (give here, postpone,
  doctor) or not yet with a date. A result that waits for an answer is not planned.
- Facts that describe today only (fever, an injury, a recent COVID-19 infection) are
  taken as "no" on later dates.
- A vaccine that is not recommended today is checked again on each coming birthday,
  so a recommendation that starts with an age (RSV at 75, zoster at 65) appears.
- Each vaccine is followed until its first dose more than HORIZON_YEARS away, so the
  booster after a series is always shown once.
- Without a booklet, or under 16, only today's doses are listed: later doses depend
  on the record or on the doctor.
"""
from __future__ import annotations

import datetime as dt

from ..knowledge.loader import Bundle
from .context import RDose
from .dates import add_years, birthday
from .models import VACCINES, Case, PlannedDose, VaccineResult

HORIZON_YEARS = 10
MAX_DOSES = 14                       # per vaccine; yearly vaccines reach the horizon first
DUE = ("give-here", "postpone", "doctor")
TODAY_ONLY_FACTS = {"fever": "no", "post_exposure": "no", "covid_recent": "no"}
SERIES = {"tbe": 3, "zoster": 2}     # primary series length (D01 p.22, p.15)


def _given(vid: str, day: dt.date, n: int, case: Case) -> RDose:
    """The dose the plan assumes was given: the kind today's rules ask for."""
    antigens: tuple[str, ...] = (vid,)
    valency = kind = None
    if vid == "dtp":
        antigens = ("d", "T", "pa") if case.facts.get("contact_infants") == "yes" else ("d", "T")
    elif vid == "pneumo":
        valency = "PCV20"            # one conjugate dose PCV20/21 completes it (D01 p.15)
    elif vid == "zoster":
        kind = "subunit"
    elif vid == "mening":
        antigens = ("MenACWY", "MenB")
    return RDose(id=f"plan:{vid}:{n}", vaccine=vid, antigens=antigens, valency=valency, product_kind=kind,
                 date=day, dose_no=None, provenance="documented")


def _step(vid: str, history: list[RDose]) -> tuple[str, int | None, int | None]:
    """series n of m, booster, season or single, counting the doses given so far."""
    if vid in ("influenza", "covid19"):
        return "season", None, None
    if vid in SERIES:
        n = sum(d.vaccine == vid and (vid != "zoster" or d.product_kind == "subunit") for d in history)
        if n <= SERIES[vid]:
            return "series", n, SERIES[vid]
        return "booster", None, None
    if vid == "dtp":
        return "booster", None, None
    return "single", None, None


def _cite(r: VaccineResult) -> list[str]:
    if r.calculation:
        return list(r.calculation.cite)
    return next((list(x.cite) for x in r.reasons if x.cite), [])


def plan_vaccine(vid: str, start: dt.date, first: VaccineResult, case: Case, kb: Bundle,
                 history: list[RDose], until: dt.date, evaluate_vaccine, trigger: str = "schedule") -> list[PlannedDose]:
    later = case.model_copy(update={"facts": {**case.facts, **TODAY_ONLY_FACTS}})
    out: list[PlannedDose] = []
    hist, day, r = list(history), start, first
    while len(out) < MAX_DOSES:
        latest = None
        if r.verdict in DUE:
            when = day
        elif r.verdict in ("not-yet", "nothing-due") and r.status != "not-recommended" \
                and r.next_dose.kind in ("date", "range") and r.next_dose.date:
            when, latest = r.next_dose.date, r.next_dose.latest
            r, _ = evaluate_vaccine(vid, later, kb, when, hist, False)
            if r.verdict not in DUE:          # on that date it needs an answer first: stop here
                break
        else:
            break
        hist.append(_given(vid, when, len(out), case))
        step, n, of = _step(vid, hist)
        out.append(PlannedDose(vaccine=vid, date=when, latest=latest, where="doctor" if r.verdict == "doctor" else "here",
                               step=step, dose_no=n, of=of, trigger=trigger if not out else "schedule", cite=_cite(r)))
        if when > until:                       # the first dose past the horizon is the last one shown
            break
        day = when
        r, _ = evaluate_vaccine(vid, later, kb, day, hist, False)
    return out


def build_plan(case: Case, kb: Bundle, results: dict[str, VaccineResult], history: list[RDose],
               today_only: bool, evaluate_vaccine) -> list[PlannedDose]:
    ref = case.reference_date or dt.date.today()
    until = add_years(ref, HORIZON_YEARS)
    later = case.model_copy(update={"facts": {**case.facts, **TODAY_ONLY_FACTS}})
    plan: list[PlannedDose] = []
    for vid in VACCINES:
        r = results[vid]
        if today_only:                         # no booklet, or under 16: nothing to replay
            if r.verdict in DUE:
                plan.append(PlannedDose(vaccine=vid, date=ref, where="doctor" if r.verdict == "doctor" else "here",
                                        step=_step(vid, [])[0], cite=_cite(r)))
            continue
        doses = plan_vaccine(vid, ref, r, case, kb, history, until, evaluate_vaccine)
        if not doses and r.status == "not-recommended":
            # A recommendation that starts with an age: look again on each coming birthday.
            age = ref.year - case.dob.year
            for years in range(age, age + HORIZON_YEARS + 1):
                day = birthday(case.dob, years)
                if day <= ref or day > until:
                    continue
                probe, _ = evaluate_vaccine(vid, later, kb, day, history, False)
                if probe.status != "not-recommended" and probe.verdict in DUE + ("not-yet",):
                    doses = plan_vaccine(vid, day, probe, case, kb, history, until, evaluate_vaccine, trigger="age")
                    break
        plan += doses
    return sorted(plan, key=lambda p: (p.date, VACCINES.index(p.vaccine)))
