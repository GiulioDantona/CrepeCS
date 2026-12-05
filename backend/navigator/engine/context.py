"""Evaluation context: resolved history, fact access with read tracking, rule trace."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from ..knowledge.loader import Bundle
from .dates import age_on
from .models import Calculation, Case, Firing, NextDose, Reason


@dataclass(frozen=True)
class RDose:
    """A booklet dose whose date is resolved to one exact day (one variant)."""
    id: str
    vaccine: str
    antigens: tuple[str, ...]
    valency: str | None
    product_kind: str | None
    date: dt.date
    dose_no: int | None
    provenance: str
    uncertain: bool = False

    def has(self, antigen: str) -> bool:
        return antigen in self.antigens

    @property
    def documented(self) -> bool:
        return self.provenance == "documented"


@dataclass
class Ctx:
    case: Case
    kb: Bundle
    ref: dt.date
    dob: dt.date
    age: int
    history: list[RDose]
    no_booklet: bool
    vaccine: str
    missing: set[str] = field(default_factory=set)
    fired: list[Firing] = field(default_factory=list)

    def fact(self, fid: str) -> str | None:
        v = self.case.facts.get(fid)
        if v is None:
            self.missing.add(fid)
        return v

    def fire(self, rule: str, cite: list[str], **inputs: Any) -> list[str]:
        self.fired.append(Firing(rule=rule, cite=cite, inputs={k: _plain(v) for k, v in inputs.items()}))
        return cite

    def doses(self, vaccine: str | None = None, antigen: str | None = None) -> list[RDose]:
        out = [d for d in self.history
               if (vaccine is None or d.vaccine == vaccine) and (antigen is None or d.has(antigen))]
        return sorted(out, key=lambda d: d.date)

    def age_at(self, day: dt.date) -> int:
        return age_on(self.dob, day)


def _plain(v: Any) -> Any:
    if isinstance(v, (dt.date,)):
        return v.isoformat()
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v


def R(code: str, cite: list[str] | None = None, **params: Any) -> Reason:
    return Reason(code=code, params={k: _plain(v) for k, v in params.items()}, cite=cite or [])


@dataclass
class Assessment:
    status: str
    next_dose: NextDose
    dose_kind: str | None = None
    recommended: str = "yes"          # yes | no | unknown | pending | on-request
    indication: str | None = None     # age | risk | pregnancy | exposure | occupational | catch-up | series
    insurance: str = "unknown"        # covered | not-reimbursed | unknown | medical-order
    reasons: list[Reason] = field(default_factory=list)
    doctor: list[Reason] = field(default_factory=list)
    dont_know: list[Reason] = field(default_factory=list)
    pending: list[Reason] = field(default_factory=list)
    postpone: list[Reason] = field(default_factory=list)
    warnings: list[Reason] = field(default_factory=list)
    calculation: Calculation | None = None

    @property
    def due_now(self) -> bool:
        return self.next_dose.kind == "now" and self.status not in ("up-to-date", "not-recommended")


NOW = NextDose(kind="now")
NONE = NextDose(kind="none")


def due_at(day: dt.date, ref: dt.date) -> NextDose:
    """A dose that becomes due on `day`: now (due since day) or a future date."""
    if day <= ref:
        return NextDose(kind="now", date=day)
    return NextDose(kind="date", date=day)


@dataclass
class Option:
    """One way a vaccine can be indicated, with the fact that decides it."""
    kind: str                 # age | risk | pregnancy | exposure | occupational | catch-up
    value: str | None         # yes | no | unknown | None (not asked yet)
    insurance: str            # covered | not-reimbursed | medical-order
    reason: Reason
    fact: str | None = None


def decide(options: list[Option]) -> tuple[str, str | None, str, list[Reason], list[str]]:
    """Combine indication options -> (recommended, indication, insurance, reasons, undecided facts)."""
    yes = [o for o in options if o.value == "yes"]
    undecided = [o for o in options if o.value in (None, "unknown")]
    undecided_facts = [o.fact for o in undecided if o.fact]
    if yes:
        covered = [o for o in yes if o.insurance == "covered"]
        best = covered[0] if covered else yes[0]
        insurance = best.insurance
        if not covered and any(o.insurance == "covered" for o in undecided):
            insurance = "unknown"
        return "yes", best.kind, insurance, [o.reason for o in yes], undecided_facts
    if any(o.value is None for o in options):
        return "pending", None, "unknown", [], undecided_facts
    if any(o.value == "unknown" for o in options):
        return "unknown", None, "unknown", [], undecided_facts
    return "no", None, "not-reimbursed", [], []
