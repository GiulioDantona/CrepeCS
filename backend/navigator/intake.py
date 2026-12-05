"""Filled paper questionnaire (frontend/intake-form.html) -> visit fields.

Claude only transcribes the ticks and the handwritten birth date and canton, each with a
"certain" mark. This module then keeps only what is certain and valid; everything else is
listed for the pharmacist to check on the sheet and enter by hand (same accuracy rule as the
booklet reader). It never decides a status: the engine does that from the visit, as always.
The sheet has no name field, and the prompt tells Claude not to transcribe names.
"""
from __future__ import annotations

import datetime as dt
import json
import re

from pydantic import BaseModel

from .booklet.reader import ReaderUnavailable, ask_claude
from .engine.models import FIRST_FORM_FACTS, VACCINES

# Order of the boxes on the sheet (section 3 and section 4 a-f).
SHEET_VACCINES = ("influenza", "covid19", "tbe", "zoster", "dtp", "pneumo", "mening", "rsv")
BOOKLET = ("with", "phone", "home", "none")
LANGS = ("de", "fr", "it", "en")

PROMPT = """You are reading a photo of a filled-in, one-page paper questionnaire from a Swiss \
pharmacy ("Fragebogen vor dem Gespräch" / "Questionnaire avant l'entretien" / "Questionario prima \
del colloquio" / "Questionnaire before the consultation"). It may be in German, French, Italian or English.

The sheet has:
1. Date of birth in boxes (day, month, year) and "In which language would you like the explanation?" \
with tick boxes DE, FR, IT, EN.
2. The vaccination booklet: one tick among "I have it with me", "As a photo on my phone", \
"It is at home", "I have none / don't know".
3. "What are you here for today?": tick boxes, in this order: influenza (flu), COVID-19, tick-borne \
encephalitis (TBE / FSME / tiques / zecche), shingles (herpes zoster), tetanus-diphtheria-pertussis, \
pneumococcus, meningococcus, RSV; then "Don't know - please check everything" and "Other:" with a write-in line.
4. Six health questions a-f, each with three boxes yes / no / don't know: a pregnant, \
b weakened immune system, c autoimmune disease, d strong reaction to a vaccine or advised against one, \
e here because of an injury or contact with a disease, f fever or acutely ill today.
At the bottom, a staff line with "Canton" (handwritten), "booklet captured" and "checked (initials)".

Return what is marked, exactly as marked. Rules:
- A box counts as ticked when it holds a clear cross, tick or filled mark. A box that is crossed out, \
scribbled over, half-marked, or ticked together with another box of the same question is NOT certain: \
set certain to false. Never guess, never infer an answer from the other answers.
- certain: true only when you are highly confident (95 % or more) of the reading.
- dob_text: the birth date digits exactly as written, as dd.mm.yyyy when all three are written \
(keep "?" for a digit you cannot read; empty string if the boxes are empty). dob_certain: true only \
if every digit is clearly legible.
- requested: one item per vaccine box that is ticked or possibly ticked, with certain false for doubtful ones.
- health: one answer per question a-f: yes, no, unknown (the "don't know" box) or blank (no box marked).
- canton_text: the canton written in the staff line, as written (often a two-letter code such as ZH), \
else empty.
- form_language: the language the sheet is printed in.
Do not transcribe names, signatures, initials, ticket numbers or anything else about the person."""

_CERTAIN_CHOICE = lambda values: {  # noqa: E731
    "type": "object",
    "properties": {"value": {"type": "string", "enum": [*values, "blank"]}, "certain": {"type": "boolean"}},
    "required": ["value", "certain"], "additionalProperties": False,
}

SCHEMA = {
    "type": "object",
    "properties": {
        "form_language": {"type": "string", "enum": [*LANGS, "unknown"]},
        "dob_text": {"type": "string"},
        "dob_certain": {"type": "boolean"},
        "explainer_language": _CERTAIN_CHOICE(LANGS),
        "booklet": _CERTAIN_CHOICE(BOOKLET),
        "requested": {"type": "array", "items": {
            "type": "object",
            "properties": {"vaccine": {"type": "string", "enum": list(SHEET_VACCINES)}, "certain": {"type": "boolean"}},
            "required": ["vaccine", "certain"], "additionalProperties": False}},
        "check_all": _CERTAIN_CHOICE(("ticked",)),
        "other_text": {"type": "string"},
        "health": {
            "type": "object",
            "properties": {f: _CERTAIN_CHOICE(("yes", "no", "unknown")) for f in FIRST_FORM_FACTS},
            "required": list(FIRST_FORM_FACTS), "additionalProperties": False,
        },
        "canton_text": {"type": "string"},
        "canton_certain": {"type": "boolean"},
    },
    "required": ["form_language", "dob_text", "dob_certain", "explainer_language", "booklet", "requested",
                 "check_all", "other_text", "health", "canton_text", "canton_certain"],
    "additionalProperties": False,
}


class Choice(BaseModel):
    value: str
    certain: bool


class Requested(BaseModel):
    vaccine: str
    certain: bool


class RawIntake(BaseModel):
    form_language: str
    dob_text: str
    dob_certain: bool
    explainer_language: Choice
    booklet: Choice
    requested: list[Requested]
    check_all: Choice
    other_text: str
    health: dict[str, Choice]
    canton_text: str
    canton_certain: bool


def read_intake(image: bytes, media_type: str = "image/jpeg") -> RawIntake:
    text = ask_claude(image, media_type, PROMPT, SCHEMA)
    try:
        return RawIntake.model_validate(json.loads(text))
    except (ValueError, TypeError) as e:
        raise ReaderUnavailable("the reader returned an unreadable answer") from e


def _dob(text: str, ref: dt.date) -> dt.date | None:
    m = re.fullmatch(r"\s*(\d{1,2})\s*[./ ]\s*(\d{1,2})\s*[./ ]\s*(\d{4})\s*", text or "")
    if not m:
        return None
    try:
        d = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None
    return d if dt.date(1900, 1, 1) <= d <= ref else None


def normalise_intake(raw: RawIntake, ref: dt.date, cantons: set[str]) -> dict:
    """Keep only certain, valid values. Every other marked field goes to `check` with what was
    read; fields left empty on the sheet go to `blank`. Field ids match the visit form."""
    fill: dict = {"facts": {}, "requested": []}
    check: list[dict] = []
    blank: list[str] = []

    if not raw.dob_text.strip():
        blank.append("dob")
    else:
        dob = _dob(raw.dob_text, ref) if raw.dob_certain else None
        if dob:
            fill["dob"] = dob.isoformat()
        else:
            check.append({"field": "dob", "as_read": raw.dob_text})

    for key, choice, allowed in (("explainer_lang", raw.explainer_language, LANGS), ("booklet", raw.booklet, BOOKLET)):
        if choice.value == "blank":
            blank.append(key)
        elif choice.certain and choice.value in allowed:
            fill[key] = choice.value
        else:
            check.append({"field": key, "as_read": choice.value})

    for item in raw.requested:
        if item.vaccine not in VACCINES:
            continue
        if item.certain:
            fill["requested"].append(item.vaccine)
        else:
            check.append({"field": f"requested.{item.vaccine}", "as_read": ""})
    fill["requested"] = list(dict.fromkeys(fill["requested"]))
    if raw.check_all.value == "ticked":
        if raw.check_all.certain:
            fill["check_all"] = True
        else:
            check.append({"field": "check_all", "as_read": ""})
    if raw.other_text.strip():
        fill["other_text"] = raw.other_text.strip()

    for fact in FIRST_FORM_FACTS:
        ans = raw.health.get(fact)
        if ans is None or ans.value == "blank":
            blank.append(f"facts.{fact}")
        elif ans.certain and ans.value in ("yes", "no", "unknown"):
            fill["facts"][fact] = ans.value
        else:
            check.append({"field": f"facts.{fact}", "as_read": ans.value})

    code = raw.canton_text.strip().upper()
    if code:
        if raw.canton_certain and code in cantons:
            fill["canton"] = code
        else:
            check.append({"field": "canton", "as_read": raw.canton_text.strip()})

    lang = raw.form_language if raw.form_language in LANGS else None
    return {"form_language": lang, "fill": fill, "check": check, "blank": blank}
