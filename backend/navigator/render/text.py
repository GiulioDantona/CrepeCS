"""Turn engine codes into text in one language (DE/FR/EN/IT), after the decision.

The engine never sees a language; the same evaluation renders in every language.
Missing keys fall back to English, then to the key itself (a test checks DE and FR are complete).
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

from ..engine.models import Evaluation, NextDose, Question, Reason, VaccineResult
from ..knowledge.loader import Bundle

LANGS = ("de", "fr", "en", "it")
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")

# Reasons that make a result "dont-know", and who can settle each kind.
# A dont-know result always carries at least one of them (see test_invariants).
OPEN_CODES = {
    "gate.unknown": "person", "rec.unknown": "person", "covid19.recent_unknown": "person",
    "dtp.contact_unknown": "person", "entry.unknown_decides": "entry",
    "canton.healthy_only": "canton", "conflict.tetanus_injury": "doctor_canton",
}


def fmt_date(v: Any) -> str:
    if isinstance(v, dt.date):
        return v.strftime("%d.%m.%Y")
    if isinstance(v, str) and _ISO.match(v):
        return dt.date.fromisoformat(v).strftime("%d.%m.%Y")
    return str(v)


class Renderer:
    def __init__(self, kb: Bundle, lang: str):
        self.kb = kb
        self.lang = lang if lang in LANGS else "en"
        self.msgs = kb.messages.get(self.lang, {})
        self.fallback = kb.messages.get("en", {})

    # ---- basic lookup
    def has(self, key: str) -> bool:
        return key in self.msgs or key in self.fallback

    def t(self, key: str, **params: Any) -> str:
        tpl = self.msgs.get(key) or self.fallback.get(key) or key
        return _PLACEHOLDER.sub(lambda m: self._param(m.group(1), params.get(m.group(1))), tpl)

    def _param(self, name: str, v: Any) -> str:
        if v is None:
            return ""
        if name in ("fact",):
            return self.t(f"fact.{v}")
        if name in ("facts",):
            return ", ".join(self.t(f"fact.{x}") for x in v)
        if name == "vaccine":
            return self.t(f"vaccine.{v}")
        if isinstance(v, (list, tuple)):
            return " / ".join(fmt_date(x) for x in v)
        if isinstance(v, bool):
            return self.t("tri.yes" if v else "tri.no")
        return fmt_date(v)

    # ---- pieces
    def reason(self, r: Reason) -> dict:
        return {"code": r.code, "text": self.t(r.code, **r.params), "cite": r.cite}

    def next_dose(self, nd: NextDose) -> str:
        if nd.kind == "now":
            return self.t("next.now_since", date=nd.date) if nd.date else self.t("next.now")
        if nd.kind == "date":
            return self.t("next.date", date=nd.date)
        if nd.kind == "range":
            return self.t("next.range", date=nd.date, latest=nd.latest)
        if nd.kind == "after-event":
            return self.t("next.after-event", months=nd.months)
        return self.t("next.none")

    def fact_short(self, fact: str) -> str:
        return self.t(f"q.{fact}.short") if self.has(f"q.{fact}.short") else self.t(f"fact.{fact}")

    def open_items(self, r: VaccineResult) -> list[dict]:
        """What is still open in a dont-know result: a short label, who settles it, and the source."""
        items = []
        for x in r.reasons:
            who = OPEN_CODES.get(x.code)
            if who is None:
                continue
            p = x.params
            if x.code == "gate.unknown":
                labels = [self.fact_short(p["fact"])]
            elif x.code == "rec.unknown":
                labels = [self.fact_short(f) for f in p.get("facts") or []] or [self.t("open.recommendation")]
            elif x.code == "covid19.recent_unknown":
                labels = [self.fact_short("covid_recent")]
            elif x.code == "dtp.contact_unknown":
                labels = [self.fact_short("contact_infants")]
            elif x.code == "entry.unknown_decides":
                labels = [self.t("open.entry", dates=p.get("dates") or [])]
            elif x.code == "canton.healthy_only":
                labels = [self.t("open.canton_rule", canton=p.get("canton"))]
            else:
                labels = [self.t("open.sources_conflict")]
            for label in labels:
                items.append({"code": x.code, "label": label, "clarify": self.t(f"open.who.{who}"),
                              "sources": [self.citation(c) for c in x.cite if c in self.kb.citations]})
        return items

    def result(self, r: VaccineResult) -> dict:
        out = r.model_dump(mode="json")
        open_items = self.open_items(r) if r.verdict == "dont-know" else []
        verdict_text = self.t(f"verdict.{r.verdict}")
        if open_items:
            verdict_text = self.t("verdict.dont-know_on", what=", ".join(dict.fromkeys(i["label"] for i in open_items)))
        out["open"] = open_items
        out["text"] = {
            "vaccine": self.t(f"vaccine.{r.vaccine}"),
            "status": self.t(f"status.{r.status}"),
            "verdict": verdict_text,
            "permission": self.t(f"permission.{r.permission}"),
            "canton_permission": self.t(f"canton_permission.{r.canton_permission}"),
            "insurance": self.t(f"insurance.{r.insurance}"),
            "next_dose": self.next_dose(r.next_dose),
            "dose_kind": self.t(f"dose_kind.{r.dose_kind}") if r.dose_kind else "",
            "pending_on": [self.question_label(q) for q in r.pending_on],
        }
        out["reasons"] = [self.reason(x) for x in r.reasons]
        out["doctor_reasons"] = [self.reason(x) for x in r.doctor_reasons]
        out["warnings"] = [self.reason(x) for x in r.warnings]
        if r.calculation:
            c = r.calculation
            out["calculation"]["text"] = [self.t(f"calc.{s.code}", **s.params) for s in c.steps]
        cites = []
        for group in (r.reasons, r.doctor_reasons, r.warnings):
            for x in group:
                cites += x.cite
        for f in r.fired:
            cites += f.cite
        if r.calculation:   # the quotes behind the calculation are shown with it (display only)
            cites += r.calculation.cite
        out["sources"] = [self.citation(c) for c in dict.fromkeys(cites) if c in self.kb.citations]
        return out

    def question_label(self, qid: str) -> str:
        if qid.startswith("entry:"):
            return self.t("q.entry.short")
        return self.t(f"fact.{qid}")

    def question(self, q: Question) -> dict:
        out = q.model_dump(mode="json")
        if q.kind == "entry":
            out["text"] = self.t("q.entry")
            out["hint"] = ""
        else:
            out["text"] = self.t(f"q.{q.id}")
            out["hint"] = self.t(f"q.{q.id}.hint") if self.has(f"q.{q.id}.hint") else ""
        out["vaccine_names"] = [self.t(f"vaccine.{v}") for v in q.vaccines]
        if q.list_ref and q.list_ref in self.kb.risk_lists:
            spec = self.kb.risk_lists[q.list_ref]
            out["list"] = {"items": spec["items"], "source": spec.get("source"),
                           "sources": [self.citation(c) for c in spec["cite"] if c in self.kb.citations]}
        out["sources"] = [self.citation(c) for c in q.cite if c in self.kb.citations]
        return out

    def citation(self, cid: str) -> dict:
        c = self.kb.citations[cid]
        return {"id": cid, "doc": c["doc"], "page": c.get("page"), "section": c.get("section"),
                "quote": c.get("quote"), "source": c.get("source"), "source_date": c.get("source_date"),
                "source_url": c.get("source_url"), "verified": c.get("verified")}

    def evaluation(self, ev: Evaluation) -> dict:
        return {
            "knowledge_version": ev.knowledge_version,
            "reference_date": ev.reference_date.isoformat(),
            "age": ev.age, "canton": ev.canton, "under_16": ev.under_16,
            "results": [self.result(r) for r in ev.results],
            "questions": [self.question(q) for q in ev.questions],
            "bonus": [{**b.model_dump(mode="json"), "name": self.t(f"vaccine.{b.vaccine}")} for b in ev.bonus],
            "general_warnings": [self.reason(w) for w in ev.general_warnings],
        }
