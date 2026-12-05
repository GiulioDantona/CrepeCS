"""Patient explainer (Part A): what each recommended vaccine does, in plain language.

Only vaccines that are due and recommended are shown (verdict give-here, postpone or
doctor). Each gets exactly four rows: benefit, risks, whether it is worth it (as the
official recommendation states it), and how it works with the case's dates. The texts
are fixed catalog entries (explainer.v.<vaccine>.<row>, DE/FR/EN/IT) and each row
cites its sources below. No model writes this text and no brand names appear.
Practical matters (where, cost, what to bring) are left to the pharmacist and the handout.
"""
from __future__ import annotations

from ..engine.models import Evaluation, VaccineResult
from .text import Renderer, fmt_date

SHOWN_VERDICTS = ("give-here", "postpone", "doctor")
NOT_DUE = ("up-to-date", "not-recommended")
ROWS = ("benefit", "risks", "worth", "process")

# Sources per vaccine and row (ids in knowledge/citations.yaml). Every sentence of the
# catalog text must be backed by one of these; a test checks that each id exists.
RISKS = ["D01-p43-local-reactions", "D01-p43-severe-rare"]
WORTH = "D01-p43-benefit-outweighs"
CITES: dict[str, dict[str, list[str]]] = {
    "influenza": {"benefit": ["D01-p15-flu-severe", "D01-p25-flu-chronic"], "risks": RISKS,
                  "worth": ["D01-p15-flu-65", "D02-p7-flu-risk", WORTH],
                  "process": ["D02-p6-flu-65", "D01-p15-flu-timing"]},
    "covid19": {"benefit": ["D01-p16-covid-goal", "D01-p29-covid-risk"], "risks": RISKS,
                "worth": ["D01-p16-covid-65", "D01-p29-covid-risk", WORTH],
                "process": ["D01-p16-covid-65", "D01-p16-covid-6-months"]},
    "tbe": {"benefit": ["D01-p22-tbe-disease", "D01-p22-tbe-ticks", "D01-p22-tbe-area"], "risks": RISKS,
            "worth": ["D01-p22-tbe-who", WORTH],
            "process": ["D01-p22-tbe-schedule", "D01-p22-tbe-booster"]},
    "zoster": {"benefit": ["D01-p15-zoster-65", "D01-p15-zoster-why"], "risks": RISKS,
               "worth": ["D01-p15-zoster-65", "D01-p24-zoster-50", WORTH],
               "process": ["D01-p15-zoster-schedule", "D02-p19-zoster-65"]},
    "dtp": {"benefit": ["D01-p11-pertussis-goal", "D01-p26-pertussis-contacts"], "risks": RISKS,
            "worth": ["D01-p14-dtpa-25", "D01-p14-dt-45-65", "D01-p15-dt-from-65", WORTH],
            "process": ["D01-p14-dt-intervals", "D01-p15-dt-from-65"]},
    "pneumo": {"benefit": ["D01-p15-pneumo-goal", "D01-p15-pneumo-age"], "risks": RISKS,
               "worth": ["D01-p15-pneumo-65", "D01-p26-pneumo-risk", WORTH],
               "process": ["D01-p15-pneumo-65"]},
    "mening": {"benefit": ["D01-p25-mening-risk", "D01-p25-mening-exposure"], "risks": RISKS,
               "worth": ["D01-p14-mening-teen", "D01-p25-mening-risk", WORTH],
               "process": ["D01-p14-menb-teen-schedule", "D01-p26-mening-booster"]},
    "rsv": {"benefit": ["D05-p1-rsv-burden", "D05-p1-rsv-affected"], "risks": RISKS,
            "worth": ["D05-p6-rsv-75", "D05-p6-rsv-65-74", WORTH],
            "process": ["D05-p6-rsv-single-dose", "D05-p7-rsv-timing"]},
}

ORDER = ["give-here", "postpone", "doctor"]


def shown(r: VaccineResult) -> bool:
    return r.verdict in SHOWN_VERDICTS and r.status not in NOT_DUE


def source_line(rd: Renderer, cites: list[str]) -> tuple[str, list[dict]]:
    """'Source: <document>, p. 15; ...' plus the full citations for the page."""
    refs, seen = [], set()
    for cid in cites:
        c = rd.kb.citations.get(cid)
        if not c:
            continue
        ref = f"{c.get('source') or c['doc']}, {rd.t('explainer.page')} {c.get('page')}"
        if ref not in seen:
            seen.add(ref)
            refs.append(ref)
    return rd.t("explainer.source", sources="; ".join(refs)), [rd.citation(c) for c in cites if c in rd.kb.citations]


def when_sentence(rd: Renderer, r: VaccineResult) -> str:
    nd = r.next_dose
    if nd.kind == "now":
        return rd.t("explainer.when.now")
    if nd.kind == "date" and nd.date:
        return rd.t("explainer.when.date", date=nd.date)
    if nd.kind == "range" and nd.date:
        return rd.t("explainer.when.range", date=nd.date, latest=nd.latest)
    return ""


def vaccine_block(rd: Renderer, r: VaccineResult) -> dict:
    rows = []
    for row in ROWS:
        text = rd.t(f"explainer.v.{r.vaccine}.{row}")
        if row == "process":
            text = " ".join(x for x in (text, when_sentence(rd, r)) if x)
        line, sources = source_line(rd, CITES[r.vaccine][row])
        rows.append({"key": row, "label": rd.t(f"explainer.row.{row}"), "text": text,
                     "source_line": line, "sources": sources})
    return {"vaccine": r.vaccine, "name": rd.t(f"vaccine.{r.vaccine}"), "verdict": r.verdict, "rows": rows}


REMIND_DAYS = 366     # every planned dose within a year, then the next one of each vaccine


def reminders(rd: Renderer, ev: Evaluation) -> list[dict]:
    """Future dates for the calendar file (.ics), from the engine's dose plan.

    Every planned dose within the next year; after that only the next dose of each
    vaccine (the yearly flu shot is not repeated ten times).
    """
    out, later = [], set()
    for p in ev.plan:
        if p.date <= ev.reference_date:
            continue
        if (p.date - ev.reference_date).days >= REMIND_DAYS:
            if p.vaccine in later or any(x["vaccine"] == p.vaccine for x in out):
                continue
            later.add(p.vaccine)
        name = rd.t(f"vaccine.{p.vaccine}")
        out.append({"vaccine": p.vaccine, "name": name, "date": fmt_date(p.date),
                    "ics": {"date": p.date.isoformat(), "title": rd.t("explainer.ics_title", vaccine=name),
                            "description": rd.t("explainer.ics_description", vaccine=name)}})
    return out


def explainer(ev: Evaluation, rd: Renderer) -> dict:
    items = sorted((r for r in ev.results if shown(r)), key=lambda r: ORDER.index(r.verdict))
    return {
        "lang": rd.lang,
        "title": rd.t("explainer.title"),
        "intro": rd.t("explainer.intro", date=fmt_date(ev.reference_date)),
        "items": [vaccine_block(rd, r) for r in items],
        "none": "" if items else rd.t("explainer.none"),
        "reminders": reminders(rd, ev),
        "under_16": rd.t("explainer.under_16") if ev.under_16 else "",
        "disclaimer": rd.t("explainer.disclaimer"),
        "footer": rd.t("explainer.footer", date=fmt_date(ev.reference_date), version=ev.knowledge_version),
    }
