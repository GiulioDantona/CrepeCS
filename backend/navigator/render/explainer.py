"""Patient explainer (Part A): short, neutral text in the patient's language, from templates.

No model writes this text and no brand names appear: only generic vaccine names.
"""
from __future__ import annotations

from ..engine.models import Evaluation, VaccineResult
from .text import Renderer, fmt_date

# Verdicts shown to the patient, in this order; pending and "I don't know" are
# resolved at the counter before the explainer is printed, so they read "to be clarified".
ORDER = ["give-here", "doctor", "postpone", "pending", "dont-know", "not-yet", "nothing-due"]


def _line(rd: Renderer, r: VaccineResult) -> dict:
    name = rd.t(f"vaccine.{r.vaccine}")
    nd = r.next_dose
    date = nd.date if nd.kind == "date" else None
    if r.verdict == "nothing-due":
        key = "explainer.up_to_date_next" if (r.status == "up-to-date" and date) else (
            "explainer.up_to_date" if r.status == "up-to-date" else "explainer.not_recommended")
    else:
        key = f"explainer.{r.verdict}"
    text = rd.t(key, vaccine=name, date=date, months=nd.months)
    why = rd.t(f"explainer.why.{r.indication}") if r.indication and rd.has(f"explainer.why.{r.indication}") else ""
    insurance = ""
    if r.verdict in ("give-here", "doctor", "not-yet", "postpone") and r.status != "not-recommended":
        insurance = rd.t(f"explainer.insurance.{r.insurance}")
    ics = None
    if date and r.verdict in ("not-yet", "nothing-due") and r.status != "not-recommended":
        ics = {"date": date.isoformat(), "title": rd.t("explainer.ics_title", vaccine=name),
               "description": rd.t("explainer.ics_description", vaccine=name)}
    return {"vaccine": r.vaccine, "name": name, "verdict": r.verdict, "text": text, "why": why,
            "insurance": insurance, "ics": ics}


def explainer(ev: Evaluation, rd: Renderer) -> dict:
    results = sorted(ev.results, key=lambda r: ORDER.index(r.verdict))
    lines = [_line(rd, r) for r in results]
    groups = []
    for key in ("today", "doctor", "later", "done"):
        members = [l for l in lines if _group(l["verdict"], l) == key]
        if members:
            groups.append({"key": key, "title": rd.t(f"explainer.group.{key}"), "items": members})
    return {
        "lang": rd.lang,
        "title": rd.t("explainer.title"),
        "intro": rd.t("explainer.intro", date=fmt_date(ev.reference_date)),
        "groups": groups,
        "under_16": rd.t("explainer.under_16") if ev.under_16 else "",
        "insurance_note": rd.t("explainer.insurance_note"),
        "disclaimer": rd.t("explainer.disclaimer"),
        "footer": rd.t("explainer.footer", date=fmt_date(ev.reference_date), version=ev.knowledge_version),
    }


def _group(verdict: str, line: dict) -> str:
    if verdict == "give-here":
        return "today"
    if verdict in ("doctor",):
        return "doctor"
    if verdict in ("not-yet", "postpone", "pending", "dont-know"):
        return "later"
    return "done"
