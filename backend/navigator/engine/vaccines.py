"""Per-vaccine logic. Tables (intervals, ages, cantons, brands) are data; the logic of
each vaccine is a small pure function, and every rule it applies is recorded in the
trace with its citation ids (design review F13).

Each function computes the schedule status from the booklet first. Only when a dose
could be due does it read the facts that decide the recommendation, so a vaccine that
is up to date never asks a question.
"""
from __future__ import annotations

import datetime as dt

from .context import NONE, NOW, Assessment, Ctx, Option, R, decide, due_at
from .dates import (
    add_months, add_weeks, add_years, birthday, in_due_window, next_due_window_start, season_start,
)
from .models import Calculation, CalcStep, NextDose


# ---------------------------------------------------------------- helpers

def _apply_recommendation(ctx: Ctx, a: Assessment, options: list[Option], *, on_request: list[str] | None = None) -> None:
    rec, ind, ins, reasons, undecided = decide(options)
    a.recommended, a.indication = rec, ind
    if rec == "yes":
        a.insurance = ins
        a.reasons = reasons + a.reasons
    elif rec == "no":
        if on_request is not None and ctx.vaccine in ctx.case.requested:
            a.recommended, a.status, a.indication = "on-request", "on-request", "on-request"
            a.insurance = "not-reimbursed"
            a.reasons.insert(0, R(f"{ctx.vaccine}.on_request", ctx.fire(f"{ctx.vaccine}.on-request", on_request)))
        else:
            a.status = "not-recommended"
            a.next_dose = NONE
            a.insurance = "not-reimbursed"
            a.reasons.insert(0, R(f"{ctx.vaccine}.not_recommended",
                                  ctx.fire(f"{ctx.vaccine}.not-recommended", ["D02-p2-outside-art12a"], age=ctx.age),
                                  age=ctx.age))
    elif rec == "pending":
        a.pending.append(R("rec.pending", [], facts=undecided))
    else:  # unknown
        a.dont_know.append(R("rec.unknown", [], facts=undecided))


def _opt(ctx: Ctx, kind: str, fact: str, insurance: str, code: str, cite: list[str], **params) -> Option:
    value = ctx.fact(fact)
    return Option(kind=kind, value=value, insurance=insurance, fact=fact,
                  reason=R(code, ctx.fire(code, cite, **{fact: value}) if value == "yes" else cite, **params))


def _calc(rule: str, cite: list[str], last: dt.date | None, steps: list[tuple[str, dict]], result: dt.date | None) -> Calculation:
    return Calculation(rule=rule, cite=cite, last_dose=last,
                       steps=[CalcStep(code=c, params={k: (v.isoformat() if isinstance(v, dt.date) else v) for k, v in p.items()})
                              for c, p in steps],
                       result=result)


# ---------------------------------------------------------------- influenza

def influenza(ctx: Ctx) -> Assessment:
    start = season_start(ctx.ref)
    flu = ctx.doses("influenza")
    this_season = [d for d in flu if d.date >= start]
    cite = ctx.fire("influenza.season", ["D01-p15-flu-timing"], season_start=start)
    if this_season:
        nxt = next_due_window_start(dt.date(start.year + 1, 9, 1))
        return Assessment(status="up-to-date", next_dose=NextDose(kind="date", date=nxt),
                          reasons=[R("influenza.done_this_season", cite, date=this_season[-1].date, next=nxt)])
    if in_due_window(ctx.ref):
        a = Assessment(status="booster-due", next_dose=NOW, dose_kind="follow-up" if flu else "first",
                       reasons=[R("influenza.due_this_season", cite)])
    else:
        nxt = next_due_window_start(ctx.ref)
        a = Assessment(status="booster-due", next_dose=NextDose(kind="date", date=nxt),
                       dose_kind="follow-up" if flu else "first", reasons=[R("influenza.next_season", cite, date=nxt)])
    if ctx.age >= 65:
        opts = [Option("age", "yes", "covered", R("influenza.rec_age65", ctx.fire(
            "influenza.age-65", ["D01-p15-flu-65", "D02-p6-flu-65", "D02-p3-age-definition"], age=ctx.age)))]
    else:
        opts = [_opt(ctx, "pregnancy", "pregnant", "medical-order", "influenza.rec_pregnancy",
                     ["D01-p25-flu-pregnant", "D02-p7-flu-pregnant"])]
        risk = _opt(ctx, "risk", "risk_influenza", "covered", "influenza.rec_risk",
                    ["D02-p7-flu-risk", "D01-p25-flu-chronic", "D02-p7-flu-nursing-home"])
        opts.append(risk)
        if risk.value != "yes" and opts[0].value != "yes":
            opts.append(_opt(ctx, "exposure", "contact_infants", "not-reimbursed", "influenza.rec_contact_infants",
                             ["D01-p25-flu-contacts", "D02-p2-occupational-travel"]))
            if opts[-1].value != "yes":
                opts.append(_opt(ctx, "occupational", "contact_work_risk", "not-reimbursed", "influenza.rec_work_contacts",
                                 ["D01-p25-flu-staff", "D01-p25-flu-contacts", "D02-p2-occupational-travel"]))
    _apply_recommendation(ctx, a, opts, on_request=["D01-p25-flu-on-request", "D02-p2-outside-art12a"])
    return a


# ---------------------------------------------------------------- COVID-19

def covid19(ctx: Ctx) -> Assessment:
    doses = ctx.doses("covid19")
    cite_int = ["D01-p16-covid-6-months", "D01-p30-covid-interval"]
    last = doses[-1].date if doses else None
    if last:
        earliest = add_months(last, 6)
        nxt = next_due_window_start(earliest)
        calc = _calc("covid19.interval", cite_int, last,
                     [("last_dose", {"date": last}), ("plus_months", {"months": 6, "date": earliest}),
                      ("season_window", {"date": nxt})], nxt)
        if earliest > ctx.ref:
            ctx.fire("covid19.six-months", cite_int, last=last, earliest=earliest)
            return Assessment(status="up-to-date", next_dose=NextDose(kind="date", date=nxt), calculation=calc,
                              reasons=[R("covid19.recent_dose", cite_int, date=last, next=nxt)])
    else:
        calc = None
    if in_due_window(ctx.ref):
        a = Assessment(status="booster-due", next_dose=NOW, dose_kind="follow-up" if doses else "first",
                       calculation=calc, reasons=[R("covid19.due_this_season", ["D01-p16-covid-65"])])
    else:
        nxt = next_due_window_start(ctx.ref)
        a = Assessment(status="booster-due", next_dose=NextDose(kind="date", date=nxt),
                       dose_kind="follow-up" if doses else "first", calculation=calc,
                       reasons=[R("covid19.next_season", ["D01-p16-covid-65"], date=nxt)])
    if ctx.age >= 65:
        opts = [Option("age", "yes", "covered", R("covid19.rec_age65", ctx.fire(
            "covid19.age-65", ["D01-p16-covid-65", "D02-p17-covid-65", "D02-p3-age-definition"], age=ctx.age)))]
    else:
        opts = [_opt(ctx, "pregnancy", "pregnant", "medical-order", "covid19.rec_pregnancy", ["D01-p29-covid-pregnant"])]
        if opts[0].value != "yes":
            opts.append(_opt(ctx, "risk", "risk_covid19", "covered", "covid19.rec_risk",
                             ["D01-p29-covid-risk", "D01-p29-covid-trisomy", "D02-p17-covid-risk"]))
    _apply_recommendation(ctx, a, opts)
    if a.recommended == "yes" and a.due_now:
        recent = ctx.fact("covid_recent")
        if recent == "yes":
            ctx.fire("covid19.recent-event", cite_int, covid_recent="yes")
            a.status, a.next_dose = "up-to-date", NextDose(kind="after-event", months=6)
            a.reasons.append(R("covid19.recent_event", cite_int))
        elif recent == "unknown":
            a.dont_know.append(R("covid19.recent_unknown", cite_int))
        elif recent is None:
            a.pending.append(R("rec.pending", [], facts=["covid_recent"]))
    return a


# ---------------------------------------------------------------- TBE

def tbe(ctx: Ctx) -> Assessment:
    doses = ctx.doses("tbe")
    n = len(doses)
    sched = ["D01-p22-tbe-schedule"]
    if n >= 3:
        last = doses[-1].date
        nxt = add_years(last, 10)
        cite = ctx.fire("tbe.booster-10y", ["D01-p22-tbe-booster", "D02-p14-tbe-booster"], last=last, next=nxt, doses=n)
        calc = _calc("tbe.booster-10y", cite, last,
                     [("last_dose", {"date": last}), ("plus_years", {"years": 10, "date": nxt})], nxt)
        due = due_at(nxt, ctx.ref)
        if due.kind == "date":
            return Assessment(status="up-to-date", next_dose=due, calculation=calc,
                              reasons=[R("tbe.up_to_date", cite, doses=n, next=nxt)])
        a = Assessment(status="booster-due", next_dose=due, dose_kind="follow-up", calculation=calc,
                       reasons=[R("tbe.booster_due", cite, last=last, since=nxt)])
    elif n in (1, 2):
        first = doses[0].date
        if n == 1:
            nxt = add_months(first, 1)
            steps = [("first_dose", {"date": first}), ("plus_months", {"months": 1, "date": nxt})]
        else:
            # D01 p.22: doses at 0, 1 and 6-12 months, the interval between dose 2 and dose 3
            # following the licence. Dose 3 is due 6 months after dose 1 and 5 months after
            # dose 2 (the gap the timetable leaves between month 1 and month 6), whichever is
            # later, so a late dose 2 is never followed by dose 3 a month later. The licences
            # are not among our sources; a product needing a longer gap is not modelled.
            second = doses[1].date
            by_first, by_second = add_months(first, 6), add_months(second, 5)
            nxt = max(by_first, by_second)
            steps = [("first_dose", {"date": first}), ("plus_months", {"months": 6, "date": by_first}),
                     ("last_dose", {"date": second}), ("plus_months", {"months": 5, "date": by_second})]
        cite = ctx.fire("tbe.primary-series", sched + ["D01-p21-no-restart"], doses=n, next=nxt)
        calc = _calc("tbe.primary-series", cite, doses[-1].date, steps, nxt)
        due = due_at(nxt, ctx.ref)
        if due.kind == "date" and n == 2 and nxt < add_months(first, 12):
            # Dose 3: "0, 1 und 6 – 12 Monate" (D01 p.22): from 6 months, at the latest 12.
            # A late dose 2 can push the start past month 12: then a single date, no window.
            due = NextDose(kind="range", date=nxt, latest=add_months(first, 12))
        if due.kind in ("date", "range"):
            return Assessment(status="series-in-progress", next_dose=due, dose_kind="follow-up", calculation=calc,
                              indication="series", insurance="covered",
                              reasons=[R("tbe.series_next", cite, dose=n + 1, date=nxt)])
        a = Assessment(status="catch-up", next_dose=due, dose_kind="follow-up", calculation=calc,
                       reasons=[R("tbe.series_complete", cite, dose=n + 1, doses=n, since=nxt)])
    else:
        a = Assessment(status="due", next_dose=NOW, dose_kind="first",
                       reasons=[R("tbe.start_series", ctx.fire("tbe.start", sched))])
    # Recommendation: lives or stays at times in a risk area = all of Switzerland except Ticino.
    cite_area = ["D01-p22-tbe-area", "D01-p22-tbe-who", "D02-p14-tbe"]
    if ctx.case.canton != "TI" and "tbe_risk_area" not in ctx.case.facts:
        ctx.fire("tbe.risk-area-assumed", cite_area, canton=ctx.case.canton)
        opts = [Option("risk-area", "yes", "covered", R("tbe.rec_area_assumed", cite_area, canton=ctx.case.canton))]
    else:
        opts = [_opt(ctx, "risk-area", "tbe_risk_area", "covered", "tbe.rec_area", cite_area)]
    _apply_recommendation(ctx, a, opts)
    if a.recommended == "yes":
        a.reasons.append(R("tbe.okp_not_occupational", ["D02-p14-tbe-occupational"]))
    return a


# ---------------------------------------------------------------- herpes zoster

def zoster(ctx: Ctx) -> Assessment:
    doses = ctx.doses("zoster")
    sub = [d for d in doses if d.product_kind == "subunit"]
    live = [d for d in doses if d.product_kind == "live"]
    unclear = [d for d in doses if d.product_kind not in ("subunit", "live")]
    cite_s = ["D01-p15-zoster-schedule", "D02-p19-zoster-65"]
    if len(sub) >= 2:
        return Assessment(status="up-to-date", next_dose=NONE,
                          reasons=[R("zoster.complete", ctx.fire("zoster.two-doses", cite_s, doses=len(sub)))])
    a: Assessment
    if len(sub) == 1:
        d1 = sub[0].date
        nxt = add_months(d1, 2)
        cite = ctx.fire("zoster.dose2-after-2-months", cite_s, dose1=d1, dose2=nxt)
        calc = _calc("zoster.dose2", cite, d1, [("first_dose", {"date": d1}), ("plus_months", {"months": 2, "date": nxt})], nxt)
        due = due_at(nxt, ctx.ref)
        if due.kind == "date":
            # Insurance is shown as information: covered from 65, otherwise it depends on the risk group.
            return Assessment(status="series-in-progress", next_dose=due, dose_kind="follow-up", calculation=calc,
                              indication="series", insurance="covered" if ctx.age >= 65 else "unknown",
                              reasons=[R("zoster.dose2_from", cite, date=nxt, dose1=d1)])
        a = Assessment(status="catch-up", next_dose=due, dose_kind="follow-up", calculation=calc,
                       reasons=[R("zoster.dose2_due", cite, since=nxt, dose1=d1)])
    else:
        nd = NOW
        reasons = []
        if live:
            earliest = add_months(live[-1].date, 2)
            nd = due_at(earliest, ctx.ref)
            reasons.append(R("zoster.after_live", ctx.fire("zoster.after-live", ["D01-p15-zoster-live-gap"]), date=earliest))
        a = Assessment(status="due", next_dose=nd, dose_kind="first", reasons=reasons)
    if unclear:
        a.status = "info-missing"
        a.dont_know.append(R("zoster.unclear_product", ["D02-p19-zoster-subunit"], n=len(unclear)))
    if ctx.age >= 65:
        opts = [Option("age", "yes", "covered", R("zoster.rec_age65", ctx.fire(
            "zoster.age-65", ["D01-p15-zoster-65", "D02-p19-zoster-65", "D02-p3-age-definition"], age=ctx.age)))]
    elif ctx.age >= 18:
        imm = ctx.fact("immunodeficient")
        cite = ["D01-p24-zoster-50", "D02-p19-zoster-risk"] if ctx.age >= 50 else ["D01-p24-zoster-18"]
        code = "zoster.rec_immuno_50" if ctx.age >= 50 else "zoster.rec_immuno_18"
        opts = [Option("risk", imm, "covered", R(code, ctx.fire(code, cite) if imm == "yes" else cite), fact="immunodeficient")]
    else:
        opts = [Option("age", "no", "not-reimbursed", R("zoster.not_recommended", []))]
    _apply_recommendation(ctx, a, opts)
    if a.recommended == "yes":
        a.reasons.append(R("zoster.subunit_only", ["D02-p19-zoster-subunit"]))
    return a


# ---------------------------------------------------------------- diphtheria-tetanus (± pertussis, ± polio)

def dtp(ctx: Ctx) -> Assessment:
    t_doses = ctx.doses(antigen="T")
    documented = [d for d in t_doses if d.documented]
    reported = [d for d in t_doses if not d.documented]
    ctx.fire("dtp.tetanus-doses-count", ["D01-p21-tetanus-doses-count"], doses=len(t_doses), documented=len(documented))
    warnings = []
    if reported:
        warnings.append(R("dtp.reported_not_counted", ["D01-p21-undocumented-dt"],
                          n=len(reported), years=[d.date.year for d in reported]))
    pregnant = ctx.fact("pregnant")
    a: Assessment
    # --- basic immunisation (at least 3 documented doses)
    basic = "complete"
    if len(documented) >= 3:
        ctx.fire("dtp.basic-documented", ["D01-p15-dt-from-65"], documented=len(documented))
    else:
        f = ctx.fact("dt_basic_complete")
        basic = {"yes": "complete", "no": "incomplete", "unknown": "unknown", None: "pending"}[f]
        if f == "yes":
            ctx.fire("dtp.basic-confirmed", ["D01-p15-dt-from-65"], documented=len(documented))
    if basic in ("incomplete", "unknown"):
        cite = ctx.fire("dtp.catch-up-needs-doctor", ["D03-p4-catch-up", "D01-p21-undocumented-dt", "D03-p3-unknown-status"],
                        documented=len(documented), answer=basic)
        a = Assessment(status="catch-up" if basic == "incomplete" else "info-missing", next_dose=NOW,
                       dose_kind="follow-up" if t_doses else "first", insurance="medical-order", indication="catch-up",
                       warnings=warnings)
        a.doctor.append(R("dtp.catch_up_doctor", cite, documented=len(documented)))
        return a
    # --- next booster from the last documented dose, by age at that dose
    if not documented:
        a = Assessment(status="info-missing", next_dose=NOW, dose_kind="first", warnings=warnings)
        a.dont_know.append(R("dtp.no_dated_dose", ["D01-p21-undocumented-dt"]))
        return a
    last = documented[-1].date
    age_last = ctx.age_at(last)
    if age_last < 16:
        nxt = birthday(ctx.dob, 25)
        rule, cite = "dtp.before-16-at-25", ["D01-p14-dtpa-25"]
        step = ("at_age", {"age": 25, "date": nxt})
        warnings.append(R("decision.dt_before_16", cite))
    elif age_last < 25:
        nxt = add_years(last, 10)
        rule, cite = "dtp.interval-16-24", ["D01-p14-dt-intervals", "D02-p4-dt-16-24", "D01-p14-dt-age-decides"]
        step = ("plus_years", {"years": 10, "date": nxt})
    elif age_last < 65:
        nxt = add_years(last, 20)
        rule, cite = "dtp.interval-25-64", ["D01-p14-dt-intervals", "D02-p4-dt-25-64", "D01-p15-dt-before-65"]
        step = ("plus_years", {"years": 20, "date": nxt})
    else:
        nxt = add_years(last, 10)
        rule, cite = "dtp.interval-65", ["D01-p15-dt-from-65", "D02-p4-dt-65"]
        step = ("plus_years", {"years": 10, "date": nxt})
    ctx.fire(rule, cite, last=last, age_at_last=age_last, next=nxt)
    calc = _calc(rule, cite, last, [("last_dose", {"date": last, "age": age_last}), step], nxt)
    due = due_at(nxt, ctx.ref)
    if due.kind == "now":
        a = Assessment(status="booster-due", next_dose=due, dose_kind="follow-up", calculation=calc, indication="age",
                       insurance="covered", warnings=warnings,
                       reasons=[R("dtp.booster_due", cite, last=last, age_at_last=age_last, since=nxt)])
    else:
        a = Assessment(status="up-to-date", next_dose=due, dose_kind="follow-up", calculation=calc, indication="age",
                       insurance="covered", warnings=warnings,
                       reasons=[R("dtp.up_to_date", cite, last=last, age_at_last=age_last, next=nxt)])
    if basic == "pending":
        a.pending.append(R("rec.pending", [], facts=["dt_basic_complete"]))
        if a.status == "up-to-date":
            # Incomplete basic immunisation would need a catch-up now: not settled until answered.
            a.next_dose = NOW
            a.status = "info-missing"
    # --- pregnancy: dTpa in every pregnancy (doctor, D03)
    if pregnant == "yes":
        cite_p = ctx.fire("dtp.pregnancy", ["D01-p26-pertussis-pregnancy"])
        a.status, a.next_dose, a.indication, a.insurance = "booster-due", NOW, "pregnancy", "medical-order"
        a.reasons.append(R("dtp.pregnancy", cite_p))
        return a
    # --- pertussis for regular contact with infants < 6 months (dTpa)
    pa = [d for d in documented if d.has("pa") or d.has("Pa")]
    last_pa = pa[-1].date if pa else None
    if last_pa is None or add_years(last_pa, 10) <= ctx.ref:
        contact = ctx.fact("contact_infants")
        cite_c = ["D01-p26-pertussis-contacts", "D01-p26-pertussis-10y", "D01-p26-pertussis-4-weeks",
                  "D01-p21-infant-contact-dtpa"]
        if contact == "yes":
            ctx.fire("dtp.pertussis-infant-contact", cite_c, last_pertussis=last_pa)
            if a.status == "up-to-date":
                a.status, a.indication = "booster-due", "exposure"
                a.next_dose = due_at(add_weeks(last, 4), ctx.ref)
                a.insurance = "not-reimbursed"
                a.reasons.append(R("dtp.pertussis_contact", cite_c, last_pertussis=last_pa))
                a.reasons.append(R("dtp.pertussis_not_covered", ["D02-p5-pertussis-others"]))
            else:
                a.insurance = "unknown"
                a.reasons.append(R("dtp.pertussis_with_booster", cite_c, last_pertussis=last_pa))
                a.warnings.append(R("dtp.pertussis_combo_insurance", ["D02-p5-pertussis-others"]))
        elif contact == "unknown" and a.status == "up-to-date":
            a.dont_know.append(R("dtp.contact_unknown", cite_c))
    return a


# ---------------------------------------------------------------- pneumococcal

def pneumo(ctx: Ctx) -> Assessment:
    doses = ctx.doses("pneumo")
    pcv = [d for d in doses if d.valency and d.valency.startswith("PCV")]
    ppv = [d for d in doses if d.valency == "PPV23"]
    unclear = [d for d in doses if not d.valency]
    high = [d for d in pcv if d.valency in ("PCV20", "PCV21")]
    low = [d for d in pcv if d.valency in ("PCV13", "PCV15")]
    a: Assessment
    if ctx.age >= 65:
        high65 = [d for d in high if ctx.age_at(d.date) >= 65]
        if high65:
            return Assessment(status="up-to-date", next_dose=NONE, reasons=[R("pneumo.higher_valent_done", ctx.fire(
                "pneumo.higher-valent-at-65", ["D01-p16-pneumo-higher"], date=high65[-1].date), date=high65[-1].date)])
        opts = [Option("age", "yes", "covered", R("pneumo.rec_age65", ctx.fire(
            "pneumo.age-65", ["D01-p15-pneumo-65", "D02-p10-pneumo-65", "D02-p3-age-definition"], age=ctx.age)))]
        if high:
            a = Assessment(status="info-missing", next_dose=NOW, dose_kind="follow-up")
            a.dont_know.append(R("pneumo.higher_before_65", ["D01-p16-pneumo-higher"], date=high[-1].date))
        elif low:
            last = low[-1]
            nxt = add_years(last.date, 1)
            cid = "D01-p16-pneumo-pcv13" if last.valency == "PCV13" else "D01-p16-pneumo-pcv15"
            cite = ctx.fire("pneumo.after-pcv13-15", [cid], last=last.date, valency=last.valency)
            calc = _calc("pneumo.after-pcv13-15", cite, last.date,
                         [("last_dose", {"date": last.date}), ("plus_years", {"years": 1, "date": nxt})], nxt)
            a = Assessment(status="booster-due", next_dose=due_at(nxt, ctx.ref), dose_kind="follow-up", calculation=calc,
                           reasons=[R("pneumo.after_lower_pcv", cite, valency=last.valency, date=last.date, next=nxt)])
        elif ppv:
            last = ppv[-1].date
            nxt = add_months(last, 12)
            cite = ctx.fire("pneumo.after-ppv23", ["D01-p16-pneumo-ppv23", "D01-p27-pneumo-ppv23-gap"], last=last)
            calc = _calc("pneumo.after-ppv23", cite, last,
                         [("last_dose", {"date": last}), ("plus_months", {"months": 12, "date": nxt})], nxt)
            a = Assessment(status="due", next_dose=due_at(nxt, ctx.ref), dose_kind="follow-up", calculation=calc,
                           reasons=[R("pneumo.after_ppv23", cite, date=last, next=nxt)])
        else:
            a = Assessment(status="due", next_dose=NOW, dose_kind="first",
                           reasons=[R("pneumo.no_pcv_yet", ctx.fire("pneumo.none", ["D01-p16-pneumo-none"]))])
        if unclear:
            a.status = "info-missing"
            a.dont_know.append(R("pneumo.unclear_valency", ["D01-p16-pneumo-none"], n=len(unclear)))
        _apply_recommendation(ctx, a, opts)
        # OKP: once from 65 with a conjugate vaccine; extra dose only after PCV13/15 given 2023-2025.
        if a.recommended == "yes":
            if low and not high:
                if dt.date(2023, 1, 1) <= low[-1].date <= dt.date(2025, 12, 31):
                    a.insurance = "covered"
                    a.reasons.append(R("pneumo.extra_dose_covered", ["D02-p10-pneumo-extra-dose"]))
                else:
                    a.insurance = "unknown"
                    a.warnings.append(R("pneumo.extra_dose_unclear", ["D02-p10-pneumo-extra-dose", "D02-p10-pneumo-65"]))
            a.reasons.append(R("pneumo.pcv_only", ["D02-p10-pneumo-pcv-only"]))
        return a
    # under 65: risk groups only
    if pcv:
        return Assessment(status="up-to-date", next_dose=NONE, reasons=[R("pneumo.risk_pcv_done", ctx.fire(
            "pneumo.risk-one-dose", ["D01-p27-pneumo-risk-one-dose"]), date=pcv[-1].date)])
    if ppv:
        nxt = add_months(ppv[-1].date, 12)
        a = Assessment(status="due", next_dose=due_at(nxt, ctx.ref), dose_kind="follow-up",
                       reasons=[R("pneumo.after_ppv23", ["D01-p27-pneumo-ppv23-gap"], date=ppv[-1].date, next=nxt)])
    else:
        a = Assessment(status="due", next_dose=NOW, dose_kind="first")
    covered = "covered" if ctx.age >= 18 else "not-reimbursed"
    opts = [_opt(ctx, "risk", "risk_pneumo", covered, "pneumo.rec_risk",
                 ["D01-p26-pneumo-risk", "D02-p11-pneumo-risk", "D02-p10-pneumo-risk-age"])]
    _apply_recommendation(ctx, a, opts)
    if a.recommended == "yes" and ctx.age < 18:
        a.warnings.append(R("pneumo.risk_under_18_not_covered", ["D02-p10-pneumo-risk-age"]))
    return a


# ---------------------------------------------------------------- meningococcal (ACWY and B)

def mening(ctx: Ctx) -> Assessment:
    acwy = ctx.doses(antigen="MenACWY")
    menb = ctx.doses(antigen="MenB")
    if ctx.age < 20:
        # Adolescent catch-up until the 20th birthday: ACWY 1 dose, MenB 2 doses (min. 1 month apart).
        cite_age = ["D02-p12-acwy-teen", "D02-p13-menb-teen", "D01-p14-mening-teen", "D01-p14-mening-catch-up-20"]
        teen_acwy = [d for d in acwy if ctx.age_at(d.date) >= 11]
        teen_b = [d for d in menb if ctx.age_at(d.date) >= 11]
        reasons, due_parts, future, first = [], [], [], False
        if teen_acwy:
            reasons.append(R("mening.acwy_done", cite_age, date=teen_acwy[-1].date))
        else:
            due_parts.append("ACWY")
            first = first or not acwy
            reasons.append(R("mening.acwy_due", cite_age))
        if len(teen_b) >= 2:
            reasons.append(R("mening.menb_done", cite_age))
        elif len(teen_b) == 1:
            nxt = add_months(teen_b[0].date, 1)
            cite_b = ctx.fire("mening.menb-dose2", ["D01-p14-menb-teen-schedule"], dose1=teen_b[0].date, dose2=nxt)
            if nxt <= ctx.ref:
                due_parts.append("MenB")
                reasons.append(R("mening.menb_dose2_due", cite_b, dose1=teen_b[0].date, since=nxt))
            else:
                future.append(nxt)
                reasons.append(R("mening.menb_dose2_from", cite_b, dose1=teen_b[0].date, date=nxt))
        else:
            due_parts.append("MenB")
            first = first or not menb
            reasons.append(R("mening.menb_due", cite_age))
        cutoff = birthday(ctx.dob, 20)
        ctx.fire("mening.adolescent-catch-up", cite_age, age=ctx.age, until=cutoff)
        if due_parts:
            a = Assessment(status="catch-up", next_dose=NOW, dose_kind="first" if first else "follow-up",
                           indication="age", insurance="covered", reasons=reasons)
        elif future:
            return Assessment(status="series-in-progress", next_dose=NextDose(kind="date", date=min(future)),
                              dose_kind="follow-up", indication="series", reasons=reasons)
        else:
            return Assessment(status="up-to-date", next_dose=NONE, reasons=reasons)
        a.reasons.append(R("mening.catch_up_until", cite_age, date=cutoff, parts=due_parts))
        return a
    # From 20: medical risk groups (doctor) or exposure (laboratory, recruits, travel: not reimbursed).
    last = acwy[-1].date if acwy else None
    if last and add_years(last, 5) > ctx.ref:
        nxt = add_years(last, 5)
        return Assessment(status="up-to-date", next_dose=NextDose(kind="date", date=nxt),
                          reasons=[R("mening.acwy_recent", ["D01-p26-mening-booster"], date=last, next=nxt)])
    a = Assessment(status="due", next_dose=NOW, dose_kind="follow-up" if (acwy or menb) else "first")
    risk = _opt(ctx, "risk", "risk_mening", "covered", "mening.rec_risk", ["D01-p25-mening-risk", "D02-p12-mening-risk"])
    opts = [risk]
    if risk.value != "yes":
        opts.append(_opt(ctx, "exposure", "mening_exposure", "not-reimbursed", "mening.rec_exposure",
                         ["D01-p25-mening-exposure", "D02-p12-mening-no-travel-occupational"]))
    _apply_recommendation(ctx, a, opts)
    if a.recommended == "yes" and a.indication == "risk":
        a.doctor.append(R("mening.risk_group_doctor", ["D03-p3-immunodeficiency", "D01-p25-mening-risk"]))
        if ctx.age >= 25:
            a.warnings.append(R("mening.menb_off_label_25", ["D01-p25-menb-licence"]))
    return a


# ---------------------------------------------------------------- RSV

def rsv(ctx: Ctx) -> Assessment:
    doses = ctx.doses("rsv")
    cite_single = ["D05-p6-rsv-single-dose"]
    if doses:
        return Assessment(status="up-to-date", next_dose=NONE, reasons=[R("rsv.done", ctx.fire(
            "rsv.single-dose", cite_single, date=doses[-1].date), date=doses[-1].date)])
    a = Assessment(status="due", next_dose=NOW, dose_kind="first",
                   reasons=[R("rsv.single_dose_timing", cite_single + ["D05-p7-rsv-timing"])])
    nr = "not-reimbursed"
    if ctx.age >= 75:
        opts = [Option("age", "yes", nr, R("rsv.rec_age75", ctx.fire("rsv.age-75", ["D05-p6-rsv-75"], age=ctx.age)))]
    else:
        opts = [_opt(ctx, "pregnancy", "pregnant", "medical-order", "rsv.rec_pregnancy", ["D02-p21-rsv-not-covered"])]
        if opts[0].value != "yes":
            if ctx.age >= 65:
                opts.append(_opt(ctx, "risk", "risk_rsv_high", nr, "rsv.rec_risk_high", ["D05-p6-rsv-65-74"]))
            elif ctx.age >= 18:
                opts.append(_opt(ctx, "risk", "risk_rsv_very_high", nr, "rsv.rec_risk_very_high", ["D05-p6-rsv-18-64"]))
    _apply_recommendation(ctx, a, opts)
    if a.recommended == "yes" and a.indication != "pregnancy":
        a.insurance = "not-reimbursed"
        a.reasons.append(R("rsv.not_reimbursed", ["D02-p21-rsv-not-covered", "D05-p11-rsv-not-reimbursed"]))
    return a


ASSESS = {
    "influenza": influenza, "covid19": covid19, "tbe": tbe, "zoster": zoster,
    "dtp": dtp, "pneumo": pneumo, "mening": mening, "rsv": rsv,
}
