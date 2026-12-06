"""Pharmacist briefing: a short printout (one or two sheets) from the assistant to the pharmacist.

A pharmacy assistant can run the whole visit (booklet photo, booklet check, questions) and
print this page; the pharmacist reads it when they take over the client, right after. It is
not the client's handout (render/handout.py): it is in the pharmacist's language, and it puts
what still needs the pharmacist first (Marek, 06.12.2026: printed page, second template, no
reopen QR, no re-asking because the pharmacist takes over straight away).

Data for pdf-design/templates/briefing.html.j2: document, pharmacy, person, check[],
decisions[], answers[], record[], note. The page looks like the app's screens (same colours, status
marks, logo), not like the client's handout (Marek, 06.12.2026). Every text here is a catalog entry (the same words as the
results screen); the template's own words come from pdf-design/labels/<lang>.json (brief.*).
Rule, quote and calculation of each line stay in the app.
"""
from __future__ import annotations

import datetime as dt
from typing import Any

from ..booklet.normalise import UNCERTAIN_FLAGS
from ..booklet.series import series_labels
from ..engine.models import VACCINES, Case, Dose, Evaluation, VaccineResult
from .handout import DEFAULT_PHARMACY, disease, long_date, plan_entry
from .text import Renderer, fmt_date

# The six safety questions every visit asks first (frontend FIRST), in that order.
FIRST = ("pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure", "fever")
# Decisions in the order the pharmacist acts on them.
VERDICT_ORDER = ("give-here", "postpone", "doctor", "pending", "dont-know", "not-yet", "nothing-due")
ACT_NOW = ("give-here", "postpone", "doctor")
# The answer choices of every question, in the order the screen shows them.
TRI = ("yes", "no", "unknown")


def why(rd: Renderer, r: VaccineResult) -> str:
    """The one-line reason, chosen as the results screen chooses it (app.js renderResultRows)."""
    if r.verdict == "doctor" and r.doctor_reasons:
        x = r.doctor_reasons[0]
        return rd.t(x.code, **x.params)
    if r.verdict == "pending":
        return rd.t("ui.waiting_for", questions=", ".join(rd.question_label(q) for q in r.pending_on))
    if r.verdict == "dont-know":
        items = rd.open_items(r)
        if items:
            return f"{items[0]['label']}: {items[0]['clarify']}"
    if r.reasons:
        return rd.t(r.reasons[0].code, **r.reasons[0].params)
    return ""


def date_text(d: Dose) -> str:
    k = d.date.kind
    if k == "exact":
        return fmt_date(d.date.date)
    if k == "partial":
        return f"{d.date.month:02d}.{d.date.year}" if d.date.month else str(d.date.year)
    if k == "candidates":
        return " / ".join(fmt_date(x) for x in d.date.dates)
    return ""


def uncertain(d: Dose) -> bool:
    return bool(UNCERTAIN_FLAGS & set(d.flags)) or d.date.kind in ("candidates", "unknown")


def short(rd: Renderer, vid: str) -> str:
    """The short name (handout.short.*) where there is one: the page has little room."""
    for key in (f"handout.short.{vid}", f"vaccine.{vid}"):
        if rd.has(key):
            return rd.t(key)
    return vid


def vaccine_name(rd: Renderer, d: Dose) -> str:
    return disease(rd, d) if rd.has(f"vaccine.{d.vaccine}") else d.vaccine


def entry_label(rd: Renderer, d: Dose) -> str:
    return " ".join(x for x in (vaccine_name(rd, d), date_text(d)) if x)


def record(rd: Renderer, case: Case, confirmed: set[str], manual: set[str]) -> list[dict]:
    """The booklet as read, in booklet order: one section per vaccine, oldest entry first."""
    if not isinstance(case.history, list):
        return []
    labels = {x["id"]: x for x in series_labels(case.history)}
    order = {v: i for i, v in enumerate(VACCINES)}

    def key(d: Dose):
        first = d.date.date if d.date.kind == "exact" else (
            d.date.dates[0] if d.date.kind == "candidates" and d.date.dates else
            dt.date(d.date.year, d.date.month or 1, 1) if d.date.kind == "partial" else dt.date.max)
        return order.get(d.vaccine, len(order)), first

    out = []
    for d in sorted(case.history, key=key):
        lab = labels.get(d.id)
        n, of, booster = (lab["n"], lab["of"], lab["booster"]) if lab else (d.dose_no, d.dose_of, d.booster)
        dose = rd.t("ui.booster") if booster else rd.t("ui.dose_of", n=str(n), of=str(of)) if n and of else \
            rd.t("ui.dose_no", n=str(n)) if n else ""
        state = "uncertain" if uncertain(d) else "confirmed" if d.id in confirmed else "manual" if d.id in manual else ""
        notes = [rd.t(f"flag.{f}") for f in d.flags if f in UNCERTAIN_FLAGS] if state == "uncertain" else []
        if d.provenance != "documented":
            notes.append(rd.t(f"provenance_short.{d.provenance}"))
        out.append({"date": date_text(d), "vaccine": vaccine_name(rd, d), "entry": d.product_as_read or "",
                    "dose": dose, "state": state, "note": " · ".join(notes)})
    return out


def check(rd: Renderer, ev: Evaluation, case: Case, confirmed: set[str]) -> list[dict]:
    """What the pharmacist looks at first: answers that stop or change a vaccination, open
    results, booklet entries still unsure or confirmed by the assistant, general warnings."""
    out: list[dict[str, Any]] = []
    for f in FIRST:
        a = case.facts.get(f)
        if a in ("yes", "unknown"):
            out.append({"kind": "answer", "text": f"{rd.fact_short(f)}: {rd.t(f'tri.{a}')}"})
    for w in ev.general_warnings:
        out.append({"kind": "warning", "text": rd.t(w.code, **w.params)})
    # One line per open reason, with every vaccine it holds up (not the same sentence four times).
    held: dict[str, list[str]] = {}
    for r in ev.results:
        if r.verdict in ("pending", "dont-know"):
            held.setdefault(why(rd, r), []).append(short(rd, r.vaccine))
    for reason, vaccines in held.items():
        out.append({"kind": "open", "text": f"{', '.join(vaccines)}: {reason}"})
    if isinstance(case.history, list):
        for d in case.history:
            if uncertain(d):
                flags = ", ".join(rd.t(f"flag.{f}") for f in d.flags if f in UNCERTAIN_FLAGS)
                out.append({"kind": "entry", "text": " – ".join(x for x in (entry_label(rd, d), flags) if x)})
            elif d.id in confirmed:
                out.append({"kind": "confirmed", "text": f"{entry_label(rd, d)} – {rd.t('ui.confirmed')}"})
    return out


def decisions(rd: Renderer, ev: Evaluation) -> list[dict]:
    today = {p.vaccine: plan_entry(rd, p) for p in ev.plan if p.date == ev.reference_date}
    rows = []
    for r in sorted(ev.results, key=lambda r: VERDICT_ORDER.index(r.verdict) if r.verdict in VERDICT_ORDER else 99):
        acts = r.verdict in ACT_NOW
        dose = today.get(r.vaccine, {}) if acts else {}
        rows.append({
            "verdict": r.verdict, "verdict_text": rd.t(f"verdict.{r.verdict}"),
            "vaccine": short(rd, r.vaccine), "dose": dose,
            "requested": r.requested,
            "why": why(rd, r),
            "insurance": rd.t(f"insurance.{r.insurance}") if acts else "",
            "next": "" if acts else rd.next_dose(r.next_dose) if r.verdict == "not-yet" else "",
            "act": acts,
        })
    return rows


def answers(rd: Renderer, case: Case) -> list[dict]:
    """Every answer given in this visit: the safety questions first, then the follow-ups."""
    entries = {d.id: d for d in case.history} if isinstance(case.history, list) else {}
    keys = [f for f in FIRST if f in case.facts] + [f for f in case.facts if f not in FIRST]
    out = []
    for f in keys:
        if f.startswith("entry:"):
            d = entries.get(f.split(":", 1)[1])
            label = f"{rd.t('q.entry.short')}: {entry_label(rd, d)}" if d else rd.t("q.entry.short")
        else:
            label = rd.fact_short(f)
        a = case.facts[f]
        # Every choice the question offered (as on the screen: yes, no, I don't know), the chosen one marked.
        options = [{"text": rd.t(f"tri.{v}"), "value": v, "chosen": v == a} for v in TRI]
        out.append({"question": label, "ask": not f.startswith("entry:"), "answer": rd.t(f"tri.{a}"),
                    "value": a, "options": options, "first": f in FIRST})
    return out


def briefing(ev: Evaluation, rd: Renderer, case: Case, pharmacy: dict | None = None,
             confirmed: list[str] | None = None, manual: list[str] | None = None, note: str = "") -> dict:
    conf, man = set(confirmed or []), set(manual or [])
    canton = rd.kb.canton_general.get(ev.canton, {}).get("name", ev.canton)
    return {
        "document": {"lang": rd.lang, "date_display": long_date(rd, ev.reference_date),
                     "prototype_note": rd.t("handout.prototype_note"),
                     "prototype_tag": rd.t("ui.prototype"),
                     "knowledge_version": ev.knowledge_version},
        "pharmacy": {**DEFAULT_PHARMACY, **{k: v for k, v in (pharmacy or {}).items() if v}},
        "person": {"birthdate": fmt_date(case.dob), "age": ev.age, "canton": canton,
                   "no_booklet": case.history == "no-booklet"},
        "check": check(rd, ev, case, conf),
        "decisions": decisions(rd, ev),
        "answers": answers(rd, case),
        "record": record(rd, case, conf, man),
        # Free text from the assistant for the pharmacist (Marek, 06.12.2026): printed as written.
        "note": (note or "").strip(),
    }
