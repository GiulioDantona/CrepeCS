"""Dose numbering for the booklet review: which entries belong to one series, and which dose each is.

Display only: the engine counts doses itself and never reads these labels. The booklet often
does not say "dose 2", so the numbering follows the documented schedules (Marek, 05.12.2026):

- A number or "Booster" written in the booklet wins (source "read"); the count continues from it.
- Otherwise doses of a series vaccine are numbered in date order up to the series length
  (TBE 3, shingles subunit 2, MenB 2, dT basic immunisation 3); every later dose is a booster.
- An interrupted series is continued, never restarted (D01 p.21). A dose outside the documented
  window (TBE: dose 3 at 6-12 months after dose 1) is numbered on and marked "late".
- dT: only doses close together (12 months or less apart) form the basic immunisation; a lone
  dose with no close neighbour and no complete series before it gets no number, because the
  booklet may be missing the childhood doses (the follow-up question asks about them).
- Flu, COVID-19, pneumococci and RSV have no series: only numbers written in the booklet show.
"""
from __future__ import annotations

import datetime as dt

from ..engine.dates import add_months
from ..engine.models import Dose

NO_RESTART = "D01-p21-no-restart"
SERIES = {
    "tbe": {"doses": 3, "window_months": 12, "cite": ["D01-p22-tbe-schedule"]},
    "zoster": {"doses": 2, "cite": ["D01-p15-zoster-schedule", "D02-p19-zoster-65"]},
    "menb": {"doses": 2, "cite": ["D01-p14-menb-teen-schedule", "D02-p13-menb-teen"]},
    "dtp": {"doses": 3, "chain_months": 12, "cite": ["D01-p15-dt-from-65"]},
}


def _day(d: Dose) -> dt.date | None:
    k = d.date.kind
    if k == "exact":
        return d.date.date
    if k == "partial":
        return dt.date(d.date.year, d.date.month or 1, 1)
    if k == "candidates" and d.date.dates:
        return min(d.date.dates)
    return None


def _series_key(d: Dose) -> str | None:
    if d.vaccine == "tbe":
        return "tbe"
    if d.vaccine == "zoster" and d.product_kind != "live":
        return "zoster"
    if d.vaccine == "mening" and "MenB" in d.antigens:
        return "menb"
    if d.vaccine == "dtp":
        return "dtp"
    return None


def _label(d: Dose, n: int | None, of: int | None, booster: bool, source: str,
           late: bool = False, cite: list[str] | None = None) -> dict:
    return {"id": d.id, "n": n, "of": of, "booster": booster, "source": source, "late": late, "cite": cite or []}


def series_labels(history: list[Dose]) -> list[dict]:
    labels: dict[str, dict] = {}
    groups: dict[str, list[Dose]] = {}
    for d in history:
        key = _series_key(d)
        if key and _day(d):
            groups.setdefault(key, []).append(d)
        elif d.booster or d.dose_no:
            # Not a series we number (or no date): show what the booklet says.
            labels[d.id] = _label(d, d.dose_no, d.dose_of, d.booster and not d.dose_no, "read")
    for key, doses in groups.items():
        rule = SERIES[key]
        size, cite = rule["doses"], rule["cite"]
        doses.sort(key=_day)
        count, start, prev, complete = 0, None, None, False
        for i, d in enumerate(doses):
            day = _day(d)
            if d.booster and not d.dose_no:
                labels[d.id] = _label(d, None, None, True, "read", cite=cite)
                complete = True
            elif d.dose_no:
                count = d.dose_no
                start = day if count == 1 else start
                complete = count >= size
                labels[d.id] = _label(d, count, d.dose_of or size, False, "read", cite=cite)
            elif complete:
                labels[d.id] = _label(d, None, None, True, "dates", cite=cite)
            elif count == 0:
                nxt = doses[i + 1] if i + 1 < len(doses) else None
                lone = "chain_months" in rule and not (nxt and _day(nxt) <= add_months(day, rule["chain_months"]))
                if not lone:
                    count, start = 1, day
                    labels[d.id] = _label(d, 1, size, False, "dates", cite=cite)
            else:
                count += 1
                if "window_months" in rule:
                    late = bool(start) and day > add_months(start, rule["window_months"])
                else:
                    late = "chain_months" in rule and day > add_months(_day(prev), rule["chain_months"])
                labels[d.id] = _label(d, count, size, False, "dates", late, cite + ([NO_RESTART] if late else []))
                complete = count >= size
            prev = d
    return [labels[d.id] for d in history if d.id in labels]
