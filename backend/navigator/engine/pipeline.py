"""Generic pipeline per vaccine: assessment -> canton -> national gates -> OKP -> verdict.
Then uncertain booklet entries (variants) and the follow-up questions (probing).
"""
from __future__ import annotations

import datetime as dt
import itertools

from ..knowledge.loader import Bundle
from .context import NONE, Assessment, Ctx, R, RDose
from .dates import age_on, birthday, partial_bounds
from .models import (
    FIRST_FORM_FACTS, VACCINES, BonusEntry, Case, Dose, Evaluation, Question, Reason, VaccineResult,
)
from .vaccines import ASSESS

LIVE_BONUS = {"mmr", "mmrv", "varicella", "yellow-fever"}
LEVELS = ["give-here", "postpone", "dont-know", "pending", "doctor"]   # worst last
QUESTION_ORDER = [
    # first form (only if the browser did not send them)
    *FIRST_FORM_FACTS,
    # follow-up table order (requirements 1.3)
    "risk_influenza", "risk_covid19", "risk_pneumo", "risk_rsv_high", "risk_rsv_very_high", "risk_mening",
    "tbe_risk_area", "covid_recent", "contact_infants", "contact_work_risk", "dt_basic_complete",
    "mening_exposure",
]
QUESTION_GROUP = {
    **{f: "first-form" for f in FIRST_FORM_FACTS},
    "risk_influenza": "risk", "risk_covid19": "risk", "risk_pneumo": "risk", "risk_rsv_high": "risk",
    "risk_rsv_very_high": "risk", "risk_mening": "risk", "tbe_risk_area": "tbe", "covid_recent": "covid",
    "contact_infants": "exposure", "contact_work_risk": "exposure", "dt_basic_complete": "dt",
    "mening_exposure": "exposure",
}
QUESTION_CITE = {
    "tbe_risk_area": ["D01-p22-tbe-area", "D02-p14-tbe"],
    "covid_recent": ["D01-p16-covid-6-months"],
    "contact_infants": ["D01-p26-pertussis-contacts", "D01-p25-flu-contacts"],
    "contact_work_risk": ["D01-p25-flu-staff"],
    "dt_basic_complete": ["D01-p15-dt-from-65", "D01-p21-undocumented-dt"],
    "mening_exposure": ["D01-p25-mening-exposure"],
    "fever": ["D01-p43-acute-illness"],
    "pregnant": ["D03-p4-pregnancy"],
    "immunodeficient": ["D03-p3-immunodeficiency"],
    "contraindication": ["D01-p43-contraindication"],
    "post_exposure": ["D03-p4-post-exposure"],
}


# ---------------------------------------------------------------- one vaccine, one resolved history

def evaluate_vaccine(vid: str, case: Case, kb: Bundle, ref: dt.date, history: list[RDose], no_booklet: bool) -> tuple[VaccineResult, set[str]]:
    age = age_on(case.dob, ref)
    ctx = Ctx(case=case, kb=kb, ref=ref, dob=case.dob, age=age, history=history, no_booklet=no_booklet, vaccine=vid)
    rule = kb.canton_rule(case.canton, vid)
    general = kb.canton_general[case.canton]
    flags = general.get("flags") or {}
    cite_row, cite_general = [rule["cite"]], [general["cite"]]
    requested = vid in case.requested
    perm_raw = rule["permission"]

    if age < 16:
        cite = ctx.fire("national.min-age-16", ["D03-p3-min-age", "D03-p3-pharmacists-16"], age=age)
        r = R("national.under_16", cite, age=age)
        return VaccineResult(
            vaccine=vid, requested=requested, status="outside-scope", next_dose=NONE, permission="doctor",
            canton_permission=perm_raw, insurance="medical-order", verdict="doctor", reasons=[r],
            doctor_reasons=[r], fired=ctx.fired), ctx.missing

    a: Assessment = ASSESS[vid](ctx)
    warnings: list[Reason] = list(a.warnings)
    reasons: list[Reason] = list(a.reasons)

    # ---- no booklet: unknown status without a record -> medical order (D03 p.3)
    if no_booklet and a.recommended not in ("no", "on-request") and a.status not in ("not-recommended", "on-request"):
        cite = ctx.fire("national.no-record", ["D03-p3-unknown-status"])
        a.status = "info-missing"
        a.doctor.append(R("national.no_booklet", cite))
        a.insurance = "medical-order"

    # ---- canton permission (Cantonal_table.xlsx › Rules + Cantons)
    doctor: list[Reason] = list(a.doctor)
    dont_know: list[Reason] = list(a.dont_know)
    pending: list[Reason] = list(a.pending)
    postpone: list[Reason] = list(a.postpone)
    canton_doctor = False
    if perm_raw == "not-in-list":
        canton_doctor = True
        doctor.append(R("canton.not_in_list", ctx.fire("canton.not-in-list", cite_row), canton=case.canton))
    elif perm_raw == "follow-up-only":
        if a.dose_kind == "first":
            canton_doctor = True
            doctor.append(R("canton.first_dose_doctor", ctx.fire("canton.follow-up-only-first", cite_row), canton=case.canton))
        else:
            reasons.append(R("canton.follow_up_allowed", ctx.fire("canton.follow-up-only-later", cite_row), canton=case.canton))
    if rule["min_age"] and age < rule["min_age"] and perm_raw != "not-in-list":
        canton_doctor = True
        doctor.append(R("canton.min_age", ctx.fire("canton.min-age", cite_row, min_age=rule["min_age"]),
                        canton=case.canton, min_age=rule["min_age"]))
    if flags.get("healthy_only") and a.indication == "risk":
        dont_know.append(R("canton.healthy_only", ctx.fire("canton.healthy-only", cite_general), canton=case.canton,
                           text=general["general_conditions"]))
    if rule.get("status_warning") and (rule["status_warning"] != "canton-text-prevails" or rule.get("note")):
        warnings.append(R(f"canton.row_{rule['status_warning']}", cite_row, canton=case.canton))
    if flags.get("assumed"):
        warnings.append(R("canton.conditions_assumed", cite_general, canton=case.canton))
    if flags.get("pre2027_reimbursement"):
        warnings.append(R("canton.pre2027_reimbursement", cite_general, canton=case.canton,
                          text=general["general_conditions"]))
    if flags.get("permit_note"):
        warnings.append(R("canton.permit_needed", cite_general, canton=case.canton))
    if flags.get("no_polio_combo") and vid == "dtp":
        warnings.append(R("canton.no_polio_combo", cite_row, canton=case.canton))
    permission = "doctor" if canton_doctor else ("follow-up-only" if perm_raw == "follow-up-only" else "allowed")

    # ---- national gates (D03 p.3-4) and postpone
    f = case.facts.get
    medical_order = False
    forced_due = False

    def gate(fact: str, level_yes: str, code: str, cite: list[str], *, applies: bool = True):
        nonlocal medical_order
        if not applies:
            return
        v = f(fact)
        if v is None:
            ctx.missing.add(fact)
            pending.append(R("gate.pending", [], fact=fact))
        elif v == "unknown":
            dont_know.append(R("gate.unknown", cite, fact=fact))
        elif v == "yes":
            ctx.fire(f"gate.{fact}", cite)
            if level_yes == "doctor":
                doctor.append(R(code, cite))
                medical_order = medical_order or code in ("gate.pregnant", "gate.immunodeficient", "gate.post_exposure")
            else:
                postpone.append(R(code, cite))

    gate("pregnant", "doctor", "gate.pregnant", ["D03-p4-pregnancy"])
    gate("immunodeficient", "doctor", "gate.immunodeficient", ["D03-p3-immunodeficiency"])
    gate("autoimmune", "doctor", "gate.autoimmune_canton", cite_general,
         applies="autoimmune" in (flags.get("excludes") or []))
    gate("contraindication", "doctor", "gate.contraindication", ["D01-p43-contraindication"])
    # post-exposure: tetanus after an injury is a documented conflict (D02 p.4 vs D03 p.4)
    pe = f("post_exposure")
    if pe is None:
        ctx.missing.add("post_exposure")
        pending.append(R("gate.pending", [], fact="post_exposure"))
    elif pe == "unknown":
        dont_know.append(R("gate.unknown", ["D03-p4-post-exposure"], fact="post_exposure"))
    elif pe == "yes":
        if vid == "dtp" and not any(r.code == "dtp.catch_up_doctor" for r in doctor):
            forced_due = True
            cite = ctx.fire("conflict.tetanus-after-injury", ["D02-p4-tetanus-injury", "D03-p4-tetanus-exception"])
            dont_know.append(R("conflict.tetanus_injury", cite))
        else:
            cite = ctx.fire("gate.post-exposure", ["D03-p4-post-exposure"])
            doctor.append(R("gate.post_exposure", cite))
            medical_order = True
            forced_due = forced_due or vid == "dtp"
    gate("fever", "postpone", "gate.fever", ["D01-p43-acute-illness"])

    # ---- OKP 2027
    insurance = a.insurance
    if a.status == "not-recommended":
        insurance = "not-reimbursed"
    elif medical_order or a.insurance == "medical-order" or (no_booklet and a.recommended != "no"):
        insurance = "medical-order"
    if insurance == "covered":
        reasons.append(R("okp.franchise", ["D02-p2-franchise"]))

    # ---- verdict in two steps (design F1, F2)
    due_now = a.due_now or forced_due
    if a.status in ("up-to-date", "not-recommended") and not forced_due:
        verdict = "nothing-due"
    elif not due_now:
        verdict = "not-yet"
    elif a.recommended == "pending":
        # Whether the vaccine is needed at all is still open: ask before anything else.
        verdict = "pending"
    elif a.recommended == "unknown":
        verdict = "dont-know"
    else:
        level = "give-here"
        for lvl, items in (("postpone", postpone), ("dont-know", dont_know), ("pending", pending), ("doctor", doctor)):
            if items and LEVELS.index(lvl) > LEVELS.index(level):
                level = lvl
        verdict = level

    pending_on = sorted({fid for r in pending for fid in (r.params.get("facts") or [r.params.get("fact")]) if fid})
    return VaccineResult(
        vaccine=vid, requested=requested, status=a.status, next_dose=a.next_dose, dose_kind=a.dose_kind,
        permission=permission, canton_permission=perm_raw, insurance=insurance, verdict=verdict,
        indication=a.indication, reasons=reasons + ([] if verdict != "dont-know" else dont_know),
        doctor_reasons=doctor if verdict == "doctor" else [], warnings=warnings, fired=ctx.fired,
        calculation=a.calculation, pending_on=pending_on if verdict == "pending" else [],
    ), ctx.missing


# ---------------------------------------------------------------- uncertain entries

# Ages at which a rule reads the person's age on the day of a dose: dT interval bands
# (16, 25, 65), pneumococcal conjugate at 65+, meningococcal adolescent doses (11+).
# A rule that adds another age-at-dose threshold must add it here (test_rules checks).
AGE_AT_DOSE_BANDS = (11, 16, 25, 65)
MAX_VARIED = 4    # uncertain entries per vaccine whose readings are combined


def date_options(d: Dose, dob: dt.date, ref: dt.date) -> list[dt.date]:
    k = d.date.kind
    if k == "exact":
        return [d.date.date]
    if k == "partial":
        lo, hi = partial_bounds(d.date.year, d.date.month)
        lo, hi = max(lo, dob), min(hi, ref)
        if lo >= hi:
            return [lo]
        # The first and last day stand for the whole period only while the person's age band
        # stays the same: the dT interval jumps at 65 (+20 years before, +10 after), so a dose
        # in mid-year can give another answer than both ends. Add the day before and the day
        # of each band birthday inside the period, so every stretch is tried at both its ends.
        out = {lo, hi}
        for age in AGE_AT_DOSE_BANDS:
            b = birthday(dob, age)
            if lo < b <= hi:
                out |= {b - dt.timedelta(days=1), b}
        return sorted(out)
    if k == "candidates":
        inside = sorted({x for x in d.date.dates if dob <= x <= ref})
        return inside or sorted(set(d.date.dates)) or [dob]
    return [dob, ref]


def _rdose(d: Dose, day: dt.date, uncertain: bool) -> RDose:
    return RDose(id=d.id, vaccine=d.vaccine, antigens=tuple(d.antigens), valency=d.valency,
                 product_kind=d.product_kind, date=day, dose_no=d.dose_no, provenance=d.provenance, uncertain=uncertain)


def _relevant(vid: str, d: Dose) -> bool:
    return d.vaccine == vid or (vid == "dtp" and "T" in d.antigens)


def result_key(r: VaccineResult) -> tuple:
    nd = r.next_dose
    # "due since" does not change what happens today; only future dates do.
    return (r.status, nd.kind, None if nd.kind == "now" else nd.date, nd.latest, nd.months, r.permission, r.insurance, r.verdict, r.dose_kind)


def evaluate_case(case: Case, kb: Bundle) -> tuple[dict[str, VaccineResult], dict[str, set[str]], list[Question]]:
    ref = case.reference_date or dt.date.today()
    no_booklet = case.history == "no-booklet"
    doses: list[Dose] = [] if no_booklet else list(case.history)
    results: dict[str, VaccineResult] = {}
    missing: dict[str, set[str]] = {}
    entry_questions: list[Question] = []
    opts = {d.id: date_options(d, case.dob, ref) for d in doses}
    for vid in VACCINES:
        # Readings are combined for the MAX_VARIED entries that could be the most recent, since
        # most rules read the last dose. Older ones are each tried alone below, so no entry is
        # fixed to one reading without a question or a warning (booklet order says nothing).
        open_entries = sorted((d for d in doses if _relevant(vid, d) and len(opts[d.id]) > 1
                               and case.facts.get(f"entry:{d.id}") is None), key=lambda d: opts[d.id][-1])
        uncertain, older = open_entries[-MAX_VARIED:], open_entries[:-MAX_VARIED]
        unknown_entries = [d for d in doses if _relevant(vid, d) and len(opts[d.id]) > 1
                           and case.facts.get(f"entry:{d.id}") == "unknown"]
        varied = uncertain + unknown_entries

        def run(choice: dict[str, dt.date]):
            hist = [_rdose(d, choice.get(d.id, opts[d.id][0]), d.id in choice) for d in doses]
            return evaluate_vaccine(vid, case, kb, ref, hist, no_booklet)

        combos = list(itertools.product(*[opts[d.id] for d in varied])) or [()]
        outs = [run({d.id: c for d, c in zip(varied, combo)}) for combo in combos]
        base, miss = outs[0]
        for _, m in outs[1:]:
            miss |= m
        missing[vid] = miss
        keys = {result_key(o[0]) for o in outs}

        def decides_alone(d: Dose) -> bool:
            return len({result_key(run({d.id: o})[0]) for o in opts[d.id]}) > 1

        older_decisive = [d for d in older if decides_alone(d)]
        if len(keys) == 1 and not older_decisive:
            for d in varied + older:
                base.warnings.append(R("entry.no_effect", [], entry=d.id, vaccine=d.vaccine,
                                       options=[x.isoformat() for x in opts[d.id]]))
            results[vid] = base
            continue
        decisive = []
        if len(keys) > 1:
            decisive = [d for d in varied if decides_alone(d)] or varied
        decisive += older_decisive
        if any(d in unknown_entries for d in decisive):
            base = base.model_copy(update={"verdict": "dont-know"})
            # dates: the readings of the first deciding entry, so the open item can name it (display only)
            base.reasons.append(R("entry.unknown_decides", [], entries=[d.id for d in decisive],
                                  dates=[x.isoformat() for x in opts[decisive[0].id]]))
        else:
            base = base.model_copy(update={"verdict": "pending", "pending_on": [f"entry:{d.id}" for d in decisive]})
            for d in decisive:
                if not any(q.id == f"entry:{d.id}" for q in entry_questions):
                    entry_questions.append(Question(id=f"entry:{d.id}", kind="entry", vaccines=[vid], group="entry",
                                                    dose_id=d.id, options=opts[d.id]))
                else:
                    q = next(q for q in entry_questions if q.id == f"entry:{d.id}")
                    if vid not in q.vaccines:
                        q.vaccines.append(vid)
        results[vid] = base
    return results, missing, entry_questions


# ---------------------------------------------------------------- probing and the full evaluation

VERDICT_ORDER = ["give-here", "doctor", "dont-know", "pending", "postpone", "not-yet", "nothing-due"]


def _with_facts(case: Case, values: dict[str, str]) -> Case:
    return case.model_copy(update={"facts": {**case.facts, **values}})


def evaluate(case: Case, kb: Bundle) -> Evaluation:
    ref = case.reference_date or dt.date.today()
    case = case.model_copy(update={"reference_date": ref})
    age = age_on(case.dob, ref)
    results, missing, questions = evaluate_case(case, kb)
    all_missing = set().union(*missing.values()) if missing else set()
    asked: dict[str, Question] = {}
    if age >= 16:
        for fact in [q for q in QUESTION_ORDER if q in all_missing]:
            y, _, _ = evaluate_case(_with_facts(case, {fact: "yes"}), kb)
            n, _, _ = evaluate_case(_with_facts(case, {fact: "no"}), kb)
            changed = [v for v in VACCINES if result_key(y[v]) != result_key(n[v])]
            if changed:
                asked[fact] = _question(fact, changed)
        # A pending result with no decisive question: settle it if every combination of its
        # open facts gives the same answer, otherwise ask all of them (safety net, review F8).
        for vid, r in list(results.items()):
            if r.verdict != "pending" or any(vid in q.vaccines for q in list(asked.values()) + questions):
                continue
            open_facts = sorted(missing[vid] - set(case.facts))
            if not open_facts:
                continue
            ry, _, _ = evaluate_case(_with_facts(case, {k: "yes" for k in open_facts}), kb)
            rn, _, _ = evaluate_case(_with_facts(case, {k: "no" for k in open_facts}), kb)
            if result_key(ry[vid]) == result_key(rn[vid]):
                results[vid] = ry[vid]
            else:
                for fact in open_facts:
                    q = asked.get(fact) or _question(fact, [])
                    if vid not in q.vaccines:
                        q.vaccines.append(vid)
                    asked[fact] = q
    ordered_q = [asked[f] for f in QUESTION_ORDER if f in asked] + questions

    def sort_key(r: VaccineResult):
        return (0 if r.requested else 1, VERDICT_ORDER.index(r.verdict),
                0 if r.status != "not-recommended" else 1, VACCINES.index(r.vaccine))

    bonus = []
    general_warnings = []
    if case.history != "no-booklet":
        for d in case.history:
            if d.vaccine not in VACCINES:
                bonus.append(BonusEntry(vaccine=d.vaccine, date=d.date, dose_no=d.dose_no, live=d.vaccine in LIVE_BONUS))
        if any(b.live for b in bonus):
            general_warnings.append(R("bonus.live_vaccines", ["D03-p4-live-vaccines"]))
    else:
        general_warnings.append(R("national.no_booklet_general", ["D03-p3-unknown-status"]))
    if age < 16:
        general_warnings.append(R("national.under_16_general", ["D03-p3-min-age"], age=age))
    from .plan import build_plan   # plan.py replays evaluate_vaccine
    resolved = [] if case.history == "no-booklet" else \
        [_rdose(d, date_options(d, case.dob, ref)[0], False) for d in case.history]
    plan = build_plan(case, kb, results, resolved, case.history == "no-booklet" or age < 16, evaluate_vaccine)
    return Evaluation(
        knowledge_version=kb.version, reference_date=ref, age=age, canton=case.canton, under_16=age < 16,
        results=sorted(results.values(), key=sort_key), questions=ordered_q, bonus=bonus,
        general_warnings=general_warnings, plan=plan,
    )


def _question(fact: str, vaccines: list[str]) -> Question:
    return Question(id=fact, kind="tri", vaccines=list(vaccines), group=QUESTION_GROUP.get(fact, "other"),
                    list_ref=fact if fact.startswith("risk_") else None, cite=QUESTION_CITE.get(fact, []))
