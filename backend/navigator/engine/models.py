"""Data contract shared by the engine, the API and the frontend.

The engine has no language input: it returns codes and parameters only.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, Field

Tri = Literal["yes", "no", "unknown"]
VaccineId = Literal["influenza", "covid19", "tbe", "zoster", "dtp", "pneumo", "mening", "rsv"]
VACCINES: tuple[str, ...] = ("influenza", "covid19", "tbe", "zoster", "dtp", "pneumo", "mening", "rsv")
Canton = Literal[
    "AG", "AI", "AR", "BE", "BL", "BS", "FR", "GE", "GL", "GR", "JU", "LU", "NE",
    "NW", "OW", "SG", "SH", "SO", "SZ", "TG", "TI", "UR", "VD", "VS", "ZG", "ZH",
]

# First-form questions 5-10 (always shown) and the follow-up facts the engine may ask.
FIRST_FORM_FACTS = ("pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure", "fever")
FOLLOW_UP_FACTS = (
    "risk_influenza", "risk_covid19", "risk_pneumo", "risk_rsv_high", "risk_rsv_very_high", "risk_mening",
    "tbe_risk_area", "covid_recent", "contact_infants", "contact_work_risk", "dt_basic_complete",
    "mening_exposure",
)


class ExactDate(BaseModel):
    kind: Literal["exact"] = "exact"
    date: dt.date


class PartialDate(BaseModel):
    """A year alone ("1977") or a month and year: never a made-up day."""
    kind: Literal["partial"] = "partial"
    year: int
    month: int | None = None


class CandidateDates(BaseModel):
    """Digits that could be read more than one way, e.g. 19/1.16 = 19.01 or 19.11.2016."""
    kind: Literal["candidates"] = "candidates"
    dates: list[dt.date]


class UnknownDate(BaseModel):
    kind: Literal["unknown"] = "unknown"


DoseDate = Annotated[Union[ExactDate, PartialDate, CandidateDates, UnknownDate], Field(discriminator="kind")]


class Dose(BaseModel):
    id: str = Field(description="Stable id of the booklet entry, used by follow-up questions")
    vaccine: str = Field(description="A VaccineId, or a bonus vaccine id (mmr, hepb, hpv...)")
    antigens: list[str] = []
    valency: str | None = None          # pneumococcal: PCV13, PCV15, PCV20, PCV21, PPV23
    product_kind: str | None = None     # zoster: subunit | live | unknown
    date: DoseDate
    dose_no: int | None = None
    dose_of: int | None = None          # series length as written ("1/3" -> 3); display only
    booster: bool = False               # marked "Booster", "Rappel", "Auffrischung"... ; display only
    provenance: Literal["documented", "patient-reported", "transcribed"] = "documented"
    product_as_read: str | None = None  # shown only in the booklet review, never in results
    date_as_read: str | None = None     # the date as written, shown in the review when it must be entered by hand
    flags: list[str] = []               # reasons a reading was uncertain (display only)


class Case(BaseModel):
    dob: dt.date
    canton: Canton
    reference_date: dt.date | None = None   # defaults to today
    history: list[Dose] | Literal["no-booklet"] = []
    facts: dict[str, Tri] = {}
    requested: list[VaccineId] = []


class Reason(BaseModel):
    code: str
    params: dict[str, Any] = {}
    cite: list[str] = []


class Firing(BaseModel):
    rule: str
    cite: list[str]
    inputs: dict[str, Any] = {}


class NextDose(BaseModel):
    kind: Literal["now", "date", "range", "after-event", "none"]
    date: dt.date | None = None          # date: the date; now: due since (if known)
    latest: dt.date | None = None        # range: latest possible date
    months: int | None = None            # after-event: months after the event


class CalcStep(BaseModel):
    code: str
    params: dict[str, Any] = {}


class Calculation(BaseModel):
    rule: str
    cite: list[str]
    last_dose: dt.date | None
    steps: list[CalcStep]
    result: dt.date | None


Status = Literal[
    "up-to-date", "due", "booster-due", "catch-up", "series-in-progress", "info-missing",
    "not-recommended", "on-request", "outside-scope",
]
Verdict = Literal["give-here", "doctor", "dont-know", "pending", "postpone", "not-yet", "nothing-due"]
Permission = Literal["allowed", "follow-up-only", "doctor"]
Insurance = Literal["covered", "medical-order", "not-reimbursed", "unknown"]


class VaccineResult(BaseModel):
    vaccine: VaccineId
    requested: bool = False
    status: Status
    next_dose: NextDose
    dose_kind: Literal["first", "follow-up"] | None = None
    permission: Permission
    canton_permission: Literal["allowed", "follow-up-only", "not-in-list"]
    insurance: Insurance
    verdict: Verdict
    indication: str | None = None
    reasons: list[Reason] = []
    doctor_reasons: list[Reason] = []
    warnings: list[Reason] = []
    fired: list[Firing] = []
    calculation: Calculation | None = None
    pending_on: list[str] = []           # question ids this result waits for


class Question(BaseModel):
    id: str                               # a fact id, or "entry:<dose id>"
    kind: Literal["tri", "entry"]
    vaccines: list[VaccineId]
    group: str                            # risk | tbe | covid | exposure | dt | entry | other | first-form
    list_ref: str | None = None           # risk list id (knowledge risk_lists)
    dose_id: str | None = None
    options: list[dt.date] = []           # entry: candidate dates
    cite: list[str] = []


class PlannedDose(BaseModel):
    """One dose of the plan: the same rules replayed with the earlier planned doses given."""
    vaccine: VaccineId
    date: dt.date                         # the reference date for doses due today
    latest: dt.date | None = None         # end of the window the source allows (TBE dose 3)
    where: Literal["here", "doctor"]      # verdict on that date: give-here/postpone -> here
    step: Literal["series", "booster", "season", "single"]
    dose_no: int | None = None            # series: dose number ...
    of: int | None = None                 # ... of this many
    trigger: Literal["schedule", "age"] = "schedule"   # age: starts with a birthday (RSV at 75)
    cite: list[str] = []


class BonusEntry(BaseModel):
    vaccine: str
    date: DoseDate
    dose_no: int | None = None
    live: bool = False


class Evaluation(BaseModel):
    knowledge_version: str
    reference_date: dt.date
    age: int
    canton: Canton
    under_16: bool
    results: list[VaccineResult]
    questions: list[Question]
    bonus: list[BonusEntry] = []
    general_warnings: list[Reason] = []
    plan: list[PlannedDose] = []          # today's doses and the ones after, by date (engine/plan.py)
