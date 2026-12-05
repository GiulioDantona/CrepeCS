"""A4 handout for the client: Evaluation + visit data -> the case JSON of pdf-design/.

The layout lives in pdf-design/templates/impfstatus.html.j2 and is not touched here; this
module only fills its data model (see pdf-design/data/sample_meier.json):
document, pharmacy, advisor, person, items[], details[], timeline[], timeline_note,
sources[], qr_url, record[].

All texts are fixed catalog entries (handout.*, explainer.v.*), each detail answer keeps
the citation ids it rests on, and sources[] lists the documents this case actually cites.
No model writes any of it.
"""
from __future__ import annotations

import datetime as dt
from typing import Any

from ..engine.models import Case, Dose, Evaluation, VaccineResult
from .explainer import CITES, when_sentence
from .text import Renderer, fmt_date

STATUSES = ("due", "clarify", "optional", "current", "not_recommended")
WHEN_NOT_CITES = ["D01-p43-acute-illness", "D01-p43-contraindication", "D03-p4-pregnancy"]
# Reason codes that carry the cost of a vaccination.
COST_HINTS = ("okp.", "reimburs", "not_covered", "insurance", "okp_")
# Reasons that are context, not the one-line summary of a result.
DETAIL_SKIP_PREFIX = ("okp.", "canton.", "entry.", "gate.", "rec.", "national.", "decision.", "conflict.")
DETAIL_SKIP_SUFFIX = ("rec_area_assumed", "okp_not_occupational", "_insurance", "not_reimbursed",
                      "not_covered", "rec_age65", "rec_age75", "single_dose_timing", "due_this_season")
# Antigen letters as written in booklets -> catalog key.
ANTIGENS = {"d": "diphtheria", "t": "tetanus", "pa": "pertussis", "p": "pertussis",
            "ipv": "polio", "hib": "hib", "hbv": "hepb"}

DEFAULT_PHARMACY = {"name": "Musterapotheke Zürich", "address": "Musterstrasse 1, 8000 Zürich",
                    "phone": "044 000 00 00", "web": "musterapotheke.ch"}
DEFAULT_ADVISOR = {"name": "M. Keller", "role": "eidg. dipl. Apothekerin"}
QR_PLACEHOLDER = "https://example.org/impfstatus/demo"


# ---------------------------------------------------------------- status mapping

def handout_status(r: VaccineResult) -> str:
    """Engine status/verdict -> one of the five handout statuses (task spec, section 6)."""
    if r.verdict in ("give-here", "postpone", "doctor"):
        return "due"
    if r.verdict in ("pending", "dont-know") or r.status == "info-missing":
        return "clarify"
    if r.status == "on-request":
        return "optional"
    if r.status in ("not-recommended", "outside-scope"):
        return "not_recommended"
    return "current"


def age_on(dob: dt.date, day: dt.date) -> int:
    return day.year - dob.year - ((day.month, day.day) < (dob.month, dob.day))


def long_date(rd: Renderer, d: dt.date) -> str:
    months = rd.t("handout.months").split(",")
    return rd.t("handout.date_long", day=str(d.day), month=months[d.month - 1].strip(), year=str(d.year))


# ---------------------------------------------------------------- items (page 1)

def optional(rd: Renderer, key: str) -> str:
    """A catalog text that may be absent (e.g. no plain name): "" instead of the key."""
    return rd.t(key) if rd.has(key) else ""


def one_line(rd: Renderer, r: VaccineResult, status: str) -> str:
    if status == "clarify":
        return rd.t("handout.open", what=open_labels(rd, r))
    for x in r.reasons:
        if x.code.startswith(DETAIL_SKIP_PREFIX) or x.code.endswith(DETAIL_SKIP_SUFFIX):
            continue
        return rd.t(x.code, **x.params)
    return rd.t(f"status.{r.status}")


def open_labels(rd: Renderer, r: VaccineResult) -> str:
    labels = [i["label"] for i in rd.open_items(r)] if r.verdict == "dont-know" else []
    labels += [rd.question_label(q) for q in r.pending_on]
    return ", ".join(dict.fromkeys(labels)) or rd.t(f"status.{r.status}")


def next_step(rd: Renderer, r: VaccineResult, status: str) -> str:
    if r.verdict == "doctor":
        return rd.t("handout.next.doctor")
    if r.verdict == "postpone":
        return rd.t("handout.next.postpone")
    if status == "due":
        return rd.t("handout.next.here")
    if status == "clarify":
        return rd.t("handout.next.clarify")
    if status == "optional":
        return rd.t("handout.next.optional")
    if status == "not_recommended":
        return rd.t("handout.next.not_needed")
    return rd.next_dose(r.next_dose)


def summary(rd: Renderer, r: VaccineResult, status: str) -> str:
    if status == "due":
        key = "handout.summary.doctor" if r.verdict == "doctor" else "handout.summary.due"
        return rd.t(key, name=rd.t(f"handout.short.{r.vaccine}"))
    if status == "clarify":
        return rd.t("handout.summary.clarify", name=rd.t(f"handout.short.{r.vaccine}"))
    return ""


# ---------------------------------------------------------------- details (page 2+)

def qa(rd: Renderer, q: str, texts: list[str], cites: list[str]) -> dict:
    return {"q": rd.t(f"handout.q.{q}"), "a": " ".join(x for x in texts if x), "cite": cites}


def cost_cites(r: VaccineResult) -> list[str]:
    return [c for x in r.reasons + r.warnings if any(h in x.code for h in COST_HINTS) for c in x.cite]


def detail(rd: Renderer, r: VaccineResult, status: str) -> dict:
    v = r.vaccine
    c = CITES[v]
    text = lambda row: rd.t(f"explainer.v.{v}.{row}")  # noqa: E731
    where = next_step(rd, r, status) if status == "due" else ""
    facts = [x for x in (rd.next_dose(r.next_dose) if status == "due" else "", where,
                         rd.t(f"insurance.{r.insurance}") if status == "due" else "") if x]
    if status == "due":
        answers = [
            qa(rd, "why", [text("benefit"), text("worth")], c["benefit"] + c["worth"]),
            qa(rd, "how", [text("process"), when_sentence(rd, r)], c["process"]),
            qa(rd, "risks", [text("risks")], c["risks"]),
            qa(rd, "when_not", [rd.t("handout.when_not")], WHEN_NOT_CITES),
            qa(rd, "cost", [rd.t(f"explainer.insurance.{r.insurance}"), rd.t("explainer.insurance_note")], cost_cites(r)),
        ]
        proposal = rd.t({"doctor": "handout.proposal.doctor", "postpone": "handout.proposal.postpone"}
                        .get(r.verdict, "handout.proposal.here"))
    elif status == "clarify":
        # Compact blocks stay short (pdf-design README: shorten the text, never the type).
        answers = [qa(rd, "open", [rd.t("handout.open", what=open_labels(rd, r)), rd.t("handout.open_who")], [])]
        proposal = ""
    else:
        answers = [qa(rd, "why", [text("benefit")], c["benefit"]),
                   qa(rd, "how", [text("process")], c["process"])]
        proposal = ""
    return {
        "id": v, "status": status, "size": "full" if status == "due" else "compact",
        "title": rd.t(f"handout.short.{v}"), "subtitle": rd.t(f"vaccine.{v}"),
        "facts": facts, "qa": answers, "proposal": proposal,
    }


# ---------------------------------------------------------------- timeline, record, sources

def timeline(rd: Renderer, ev: Evaluation, dob: dt.date, rows: list[tuple[VaccineResult, str]]) -> list[dict]:
    stops: dict[tuple, dict] = {}
    for r, status in rows:
        if status == "due":
            key, when, age = (0, ev.reference_date.isoformat()), rd.t("handout.now"), ev.age
        elif status == "current" and r.next_dose.kind in ("date", "range") and r.next_dose.date \
                and r.next_dose.date > ev.reference_date:
            d = r.next_dose.date
            soon = (d - ev.reference_date).days < 366
            key = (1, d.isoformat() if soon else str(d.year))
            when = f"{d.month:02d}.{d.year}" if soon else str(d.year)
            age = age_on(dob, d)
        else:
            continue
        stop = stops.setdefault(key, {"when": when, "age": rd.t("handout.age_short", age=str(age)), "labels": []})
        stop["labels"].append(rd.t(f"handout.short.{r.vaccine}"))
    return [{"when": s["when"], "age": s["age"], "label": ", ".join(s["labels"])}
            for _, s in sorted(stops.items(), key=lambda kv: kv[0])]


def disease(rd: Renderer, d: Dose) -> str:
    if d.vaccine == "dtp" and d.antigens:
        names = [ANTIGENS.get(a.lower()) for a in d.antigens]
        return ", ".join(dict.fromkeys(rd.t(f"handout.antigen.{n}") for n in names if n))
    short = f"handout.short.{d.vaccine}"
    return rd.t(short) if rd.has(short) else rd.t(f"vaccine.{d.vaccine}")


def record(rd: Renderer, ev: Evaluation, case: Case) -> list[dict]:
    """Every booklet entry as it was read; dates that could be read two ways are flagged."""
    if not isinstance(case.history, list):
        return []
    effect = {}
    for r in ev.results:
        for x in r.warnings:
            if x.code == "entry.no_effect":
                effect[x.params.get("entry")] = "no_effect"
        for x in r.reasons:
            if x.code == "entry.unknown_decides":
                for e in x.params.get("entries", []):
                    effect[e] = "decides"
    out = []
    for d in case.history:
        row: dict[str, Any] = {"disease": disease(rd, d), "entry": d.product_as_read or rd.t(f"vaccine.{d.vaccine}")}
        k = d.date.kind
        if k == "exact":
            row["date"] = fmt_date(d.date.date)
        elif k == "partial":
            row["date"] = f"{d.date.month:02d}.{d.date.year}" if d.date.month else str(d.date.year)
        elif k == "candidates":
            first, *rest = d.date.dates
            row["date"] = fmt_date(first)
            row["uncertain"] = True
            note = rd.t("handout.date_uncertain", options=", ".join(fmt_date(x) for x in rest))
            tail = {"no_effect": "handout.no_effect", "decides": "handout.decides"}.get(effect.get(d.id, ""))
            row["note"] = " ".join([note] + ([rd.t(tail)] if tail else []))
        else:
            row["date"] = ""        # placed after the dated rows by pdfdesign.render()
            row["uncertain"] = True
            row["note"] = rd.t("handout.date_unknown")
        if d.provenance != "documented":
            row["note"] = " ".join(x for x in (row.get("note", ""), rd.t("handout.reported")) if x)
        out.append(row)
    return out


def sources(rd: Renderer, cite_ids: list[str]) -> list[str]:
    """The documents this case cites, each once, with title, publisher and version."""
    out, seen = [], set()
    for cid in cite_ids:
        c = rd.kb.citations.get(cid)
        if not c:
            continue
        doc = rd.kb.data["sources"].get(c["doc"], {})
        key = c.get("source") or c["doc"]
        if key in seen:
            continue
        seen.add(key)
        # Cantonal rows (T01) carry their own source; the table's publisher is not theirs.
        publisher = doc.get("publisher") if c["doc"] != "T01" else None
        parts = [c.get("source") or doc.get("title") or c["doc"], publisher, c.get("source_date")]
        out.append(", ".join(p for p in parts if p))
    return out


# ---------------------------------------------------------------- the whole case

def handout(ev: Evaluation, rd: Renderer, case: Case, pharmacy: dict | None = None,
            advisor: dict | None = None, qr_url: str | None = None) -> dict:
    rows = [(r, handout_status(r)) for r in ev.results]
    items = []
    details = []
    for r, status in rows:
        has_detail = status in ("due", "clarify", "optional")
        items.append({
            "status": status, "name": rd.t(f"handout.short.{r.vaccine}"), "name_plain": optional(rd, f"handout.plain.{r.vaccine}"),
            "detail": one_line(rd, r, status), "next_step": next_step(rd, r, status),
            "summary": summary(rd, r, status), "detail_id": r.vaccine if has_detail else None,
        })
        if has_detail:
            details.append(detail(rd, r, status))
    # Due first, then to clarify, then optional (the order of page 1).
    details.sort(key=lambda d: STATUSES.index(d["status"]))

    cites: list[str] = []
    for r in ev.results:
        for x in r.reasons + r.doctor_reasons + r.warnings:
            cites += x.cite
        for f in r.fired:
            cites += f.cite
    for d in details:
        for a in d["qa"]:
            cites += a["cite"]
    cites.append(f"T01-{ev.canton}-general")   # the canton's pharmacy rules apply to every case
    cites = list(dict.fromkeys(cites))

    canton = rd.kb.canton_general.get(ev.canton, {}).get("name", ev.canton)
    ref = ev.reference_date
    return {
        "document": {
            "title": rd.t("handout.title"), "doc_type": rd.t("handout.doc_type"),
            "date_display": long_date(rd, ref), "date_short": f"{ref.day}.{ref.month}.{ref.year}",
            "prototype_note": rd.t("handout.prototype_note"),
        },
        "pharmacy": {**DEFAULT_PHARMACY, **{k: v for k, v in (pharmacy or {}).items() if v}},
        "advisor": {**DEFAULT_ADVISOR, **{k: v for k, v in (advisor or {}).items() if v}},
        "person": {"name": rd.t("handout.person_unnamed"), "birthdate": fmt_date(case.dob), "age": ev.age,
                   "canton": canton},
        "items": items,
        "details": details,
        "timeline": timeline(rd, ev, case.dob, rows),
        "timeline_note": "",
        "sources": sources(rd, cites),
        "qr_url": qr_url or QR_PLACEHOLDER,
        "record": record(rd, ev, case),
        # Localised versions of the two rule-built texts in render.py (that file stays German).
        "status_labels": {s: rd.t(f"handout.status.{s}") for s in STATUSES},
        "summary_sentences": lead(rd, items),
    }


def lead(rd: Renderer, items: list[dict]) -> list[str]:
    """Same rule as summary_sentences() in pdf-design/render.py, with catalog texts."""
    out = [it["summary"] for it in items if it["status"] in ("due", "clarify") and it.get("summary")]
    if not any(it["status"] == "due" for it in items):
        out.insert(0, rd.t("handout.lead.none_due"))
    if any(it["status"] == "current" for it in items):
        out.append(rd.t("handout.lead.rest_current"))
    return out
