"""Deterministic normaliser: verbatim booklet rows -> engine doses with flags (design §5.3).

Never invents a day: a year alone or a month and year becomes a partial date; digits that
can be read two ways become candidate dates; anything odd is flagged for the review list.
A date or dose number the reader marks as not certain is left empty for the pharmacist.
"""
from __future__ import annotations

import datetime as dt
import difflib
import re

from ..engine.models import CandidateDates, Dose, ExactDate, PartialDate, UnknownDate
from ..knowledge.loader import Bundle, norm_product
from .schema import RawEntry

# Section headers (DE/FR/IT) -> vaccine id. Checked in order; the first hit wins.
SECTION_KEYWORDS: list[tuple[str, str]] = [
    ("andere", "other"), ("autres", "other"), ("altre", "other"), ("weitere", "other"), ("divers", "other"),
    ("fsme", "tbe"), ("zecken", "tbe"), ("tiques", "tbe"), ("zecche", "tbe"),
    ("grippe", "influenza"), ("influenza", "influenza"),
    ("zoster", "zoster"), ("zona", "zoster"), ("gurtelrose", "zoster"),
    ("pneumo", "pneumo"),
    ("meningo", "mening"),
    ("rsv", "rsv"), ("vrs", "rsv"),
    ("covid", "covid19"), ("sars", "covid19"),
    ("masern", "mmr"), ("rougeole", "mmr"), ("morbillo", "mmr"),
    ("hepatitis", "hep"), ("hepatite", "hep"), ("epatite", "hep"),
    ("tetanus", "dtp"), ("tetanos", "dtp"), ("diphther", "dtp"), ("diphter", "dtp"), ("difter", "dtp"),
    ("polio", "dtp"), ("pertussis", "dtp"), ("coqueluche", "dtp"),
]
PATIENT_REPORTED = ["lt. pat", "lt pat", "laut pat", "selon pat", "selon le patient", "secondo il paziente", "anamnest"]
TRANSCRIBED = ["recopi", "nachgetragen", "abschrift", "übertragen", "ubertragen", "trascritt", "copie"]
BOOSTER = ["booster", "rappel", "auffrisch", "richiamo"]


def section_vaccine(section: str) -> str | None:
    s = norm_text(section)
    for key, vac in SECTION_KEYWORDS:
        if key in s:
            return vac
    return None


def norm_text(text: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


# ---------------------------------------------------------------- dates

def _year(y: str, dob: dt.date, ref: dt.date) -> list[int]:
    n = int(y)
    if len(y) == 4:
        return [n]
    if len(y) == 1:
        return [2000 + n]  # single digit: decade unknown, flagged by the caller
    options = [c + n for c in (1900, 2000)]
    return [x for x in options if dob.year <= x <= ref.year] or options[:1]


def _valid(d: int, m: int, y: int) -> dt.date | None:
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


# Month words as booklets write them (DE, FR, IT, EN), accents removed, lower case. Full names
# and the usual short forms; a word is matched exactly after a trailing dot is dropped.
MONTH_WORDS: dict[str, int] = {}
for _n, _words in enumerate([
    "januar jan janner jaenner janvier janv gennaio genn gen january",
    "februar feb febr fevrier fevr fev febbraio febb february",
    "marz maerz mar marzo mars march",
    "april apr avril avr aprile",
    "mai maggio magg mag may",
    "juni jun juin giugno giu june",
    "juli jul juillet juil luglio lug july",
    "august aug aout agosto ago",
    "september sept sep septembre settembre sett set",
    "oktober okt octobre oct ottobre ott october",
    "november nov novembre",
    "dezember dez decembre dec dicembre dic december",
], start=1):
    for _w in _words.split():
        MONTH_WORDS[_w] = _n
ROMAN_MONTHS = {r: i for i, r in enumerate(
    ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii"], start=1)}


def _month_word(token: str) -> int | None:
    w = norm_text(token).rstrip(".")
    return MONTH_WORDS.get(w) or ROMAN_MONTHS.get(w)


def _day_month_year(d: int, mo: int, ys: str, dob: dt.date, ref: dt.date, flags: list[str]):
    """A day, a month and a written year -> DoseDate. Day and month are swapped only when
    the date as written cannot exist and the swapped one can (a month of 15 and a day of 4)."""
    if mo > 12 and 1 <= d <= 12:
        d, mo = mo, d
        flags.append("day-month-swapped")
    years = _year(ys, dob, ref)
    if len(ys) == 1:
        flags.append("year-digit-missing")
    dates = [x for x in (_valid(d, mo, y) for y in years) if x]
    if len(ys) == 2:
        dates = [x for x in dates if dob <= x <= ref] or dates
    if len(dates) == 1:
        return ExactDate(date=dates[0]), flags
    if dates:
        return CandidateDates(dates=dates), flags + ["century-ambiguous"]
    return UnknownDate(), [f for f in flags if f != "day-month-swapped"] + ["date-unreadable"]


def _worded_date(t: str, dob: dt.date, ref: dt.date):
    """Dates with the month as a word or a Roman numeral: '3. April 2015', '1er avril 15',
    '3 apr. 2015', 'April 3, 2015', '3.IV.2015', 'avril 2015'. None if there is no month word."""
    tokens = [x for x in re.split(r"[\s./,\-]+", t) if x]
    months = [(i, _month_word(x)) for i, x in enumerate(tokens) if not x.isdigit() and _month_word(x)]
    if len(months) != 1:
        return None
    i_month, mo = months[0]
    nums = []
    for i, x in enumerate(tokens):
        if i == i_month:
            continue
        m = re.fullmatch(r"(\d{1,4})(?:er|re|e|eme|st|nd|rd|th|°|ª|º|a)?", norm_text(x))
        if not m:
            return None              # another word: not a date this parser knows
        nums.append(m.group(1))
    if len(nums) == 1 and len(nums[0]) == 4:
        return PartialDate(year=int(nums[0]), month=mo), ["day-missing"]
    if len(nums) == 2:
        day, year = (nums[1], nums[0]) if len(nums[0]) == 4 else (nums[0], nums[1])
        if len(day) <= 2 and len(year) in (2, 4):
            return _day_month_year(int(day), mo, year, dob, ref, [])
    return None


def parse_date(text: str, dob: dt.date, ref: dt.date) -> tuple[object, list[str]]:
    """Return (DoseDate, flags)."""
    flags: list[str] = []
    t = (text or "").strip()
    if not t or t in ("?", "-", "–"):
        return UnknownDate(), ["date-missing"]
    if re.search(r"[A-Za-zÀ-ÿ]", t):
        worded = _worded_date(t, dob, ref)
        if worded:
            return worded
    t = t.replace(",", ".").replace(" ", "")
    # year only
    if re.fullmatch(r"\d{4}", t):
        return PartialDate(year=int(t)), ["year-only"]
    # year first (ISO): 2015-04-03, 2015.04.03
    m = re.fullmatch(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})", t)
    if m:
        return _day_month_year(int(m.group(3)), int(m.group(2)), m.group(1), dob, ref, flags)
    # month and year: 06.2013, 6/2013, ?.06.2013
    m = re.fullmatch(r"(?:\?+[./])?(\d{1,2})[./](\d{4})", t)
    if m:
        mo, y = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12:
            return PartialDate(year=y, month=mo), ["day-missing"]
    # day.month.year with . / or - separators
    m = re.fullmatch(r"(\d{1,2})[-./](\d{1,2})[-./](\d{1,4})", t)
    if m:
        return _day_month_year(int(m.group(1)), int(m.group(2)), m.group(3), dob, ref, flags)
    return UnknownDate(), ["date-unreadable"]


# Several dates written into one box ("12.3.15 / 14.4.15 / 20.10.15"): one dose per date.
DATE_IN_BOX = re.compile(r"\d{1,2}[./]\d{1,2}[./]\d{2,4}")


def split_dates(text: str) -> list[str]:
    found = DATE_IN_BOX.findall(text or "")
    rest = DATE_IN_BOX.sub("", text or "")
    return found if len(found) > 1 and not re.search(r"\d", rest) else [text]


def parse_candidates(cands: list[str], dob: dt.date, ref: dt.date) -> list[dt.date]:
    out = []
    for c in cands:
        d, _ = parse_date(c, dob, ref)
        if isinstance(d, ExactDate):
            out.append(d.date)
        elif isinstance(d, CandidateDates):
            out.extend(d.dates)
    return sorted(set(out))


def parse_expiry(text: str | None) -> dt.date | None:
    if not text:
        return None
    m = re.search(r"(\d{1,2})[./](\d{2,4})", text)
    if not m:
        return None
    mo, y = int(m.group(1)), int(m.group(2))
    y = y + 2000 if y < 100 else y
    try:
        return dt.date(y, mo, 28)
    except ValueError:
        return None


# ---------------------------------------------------------------- products

def match_product(text: str, kb: Bundle) -> tuple[dict | None, float]:
    """Brand record for a product as written: exact, then contained name, then fuzzy (>= 0.85)."""
    n = norm_product(text or "")
    if not n:
        return None, 0.0
    for name, rec in kb.brand_index:
        if name == n:
            return rec, 1.0
    for name, rec in kb.brand_index:
        if len(name) >= 4 and name in n:
            return rec, 0.95
    best, score = None, 0.0
    for name, rec in kb.brand_index:
        r = difflib.SequenceMatcher(None, n, name).ratio()
        if r > score:
            best, score = rec, r
    return (best, score) if score >= 0.85 else (None, score)


ORDINAL_WORDS = {
    1: ["erste", "erst", "premiere", "premier", "prima", "primo", "first"],
    2: ["zweite", "deuxieme", "seconde", "second", "seconda", "secondo"],
    3: ["dritte", "troisieme", "terza", "terzo", "third"],
}


def dose_marking(*texts: str | None) -> tuple[int | None, int | None, bool]:
    """Dose number, series length and booster, as written: '1/3', '2. Dosis', '1re dose',
    'dose 2', '2ª dose', 'zweite Dosis', 'Booster', 'Rappel'. (None, None, False) if none."""
    for t in texts:
        if not t:
            continue
        s = norm_text(t)
        m = re.search(r"\b(\d)\s*/\s*(\d)\b", s)
        if m and int(m.group(1)) <= int(m.group(2)):
            return int(m.group(1)), int(m.group(2)), False
        m = re.search(r"\b(\d)\s*(?:\.|re|ere|eme|e|a|°|º|ª|st|nd|rd|th)?\s*(?:dos|impf|inj|vacc)", s) \
            or re.search(r"\b(?:dosis|dose|dosi)\s*(?:nr\.?|no\.?|n\.?)?\s*(\d)\b", s)
        if m:
            return int(m.group(1)), None, False
        for n, words in ORDINAL_WORDS.items():
            if any(re.search(rf"\b{w}\b", s) for w in words) and re.search(r"dos|impf|inj|vacc", s):
                return n, None, False
        if any(k in s for k in BOOSTER):
            return None, None, True
    return None, None, False


def dose_number(*texts: str | None) -> int | None:
    return dose_marking(*texts)[0]


# ---------------------------------------------------------------- one row

def normalise_entry(raw: RawEntry, idx: str, dob: dt.date, ref: dt.date, kb: Bundle) -> Dose:
    flags: list[str] = []
    date, dflags = parse_date(raw.date_text, dob, ref)
    flags += dflags
    if raw.date_candidates:
        cands = parse_candidates(raw.date_candidates, dob, ref)
        if len(cands) > 1:
            date, flags = CandidateDates(dates=cands), [f for f in flags if f != "century-ambiguous"] + ["digits-ambiguous"]
        elif len(cands) == 1 and not isinstance(date, ExactDate):
            date = ExactDate(date=cands[0])
    expiry = parse_expiry(raw.sticker_expiry)
    if expiry and isinstance(date, CandidateDates):
        # A sticker is used before it expires and is rarely older than ~3 years at use.
        plausible = [d for d in date.dates if expiry - dt.timedelta(days=3 * 366) <= d <= expiry]
        if len(plausible) == 1:
            date = ExactDate(date=plausible[0])
            flags.append("resolved-by-sticker-expiry")
        elif plausible:
            date = CandidateDates(dates=plausible)
    if expiry and isinstance(date, ExactDate) and date.date > expiry:
        flags.append("after-sticker-expiry")
    if isinstance(date, ExactDate) and (date.date < dob or date.date > ref):
        flags.append("date-out-of-range")
    if raw.legibility != "clear":
        flags.append(f"legibility-{raw.legibility}")

    # Accuracy rule: a date the reader is not highly sure of is never used, not even as a
    # candidate. The dose gets no date and the pharmacist checks the booklet and enters it.
    date_as_read = raw.date_text or None
    if not raw.date_certain or raw.legibility == "illegible" or "date-unreadable" in flags:
        hints = parse_candidates(raw.date_candidates, dob, ref)
        if hints:
            date_as_read = f"{raw.date_text} ({' / '.join(x.strftime('%d.%m.%Y') for x in hints)})".strip()
        date = UnknownDate()
        flags = [f for f in flags if f not in DATE_FLAGS] + ["date-check-manually"]
    dose_no, dose_of, booster = dose_marking(raw.dose_text, raw.annotations)
    # "rappel Tétanos", "Auffrischung dT": a booster word in the product field counts too
    # (numbers there are not read: product names carry numbers, e.g. "PCV 20").
    booster = booster or (dose_no is None and any(k in norm_text(raw.product_text) for k in BOOSTER))
    if not raw.dose_certain:
        dose_no, dose_of, booster = None, None, False
        flags.append("dose-check-manually")

    note = " ".join(x for x in (raw.annotations, raw.dose_text, raw.product_text) if x)
    nn = norm_text(note)
    provenance = "documented"
    if any(k in nn for k in PATIENT_REPORTED):
        provenance = "patient-reported"
    elif any(k in nn for k in TRANSCRIBED):
        provenance = "transcribed"

    rec, score = match_product(raw.product_text, kb)
    sec = section_vaccine(raw.section)
    if rec is None:
        # Fall back to the section header, flagged.
        if sec and sec not in ("other", "hep", "mmr"):
            rec = {"vaccine": sec, "antigens": ["T", "d"] if sec == "dtp" else [sec]}
            flags.append("product-unknown-section-used")
        else:
            rec = {"vaccine": "unknown", "antigens": []}
            flags.append("product-unknown")
    elif score < 1.0 and score < 0.95:
        flags.append("product-fuzzy-match")
    vaccine = rec["vaccine"]
    if sec and sec not in ("other",) and vaccine in ("influenza", "covid19", "tbe", "zoster", "dtp", "pneumo", "mening", "rsv"):
        if sec != vaccine and not (sec == "influenza" and vaccine == "covid19"):
            flags.append("section-mismatch")
    antigens = list(rec.get("antigens") or [])
    if vaccine == "mening" and not antigens:
        antigens = ["MenACWY"]
    return Dose(
        id=idx, vaccine=vaccine, antigens=antigens, valency=rec.get("valency"),
        product_kind=rec.get("kind") if vaccine == "zoster" else None,
        date=date, dose_no=dose_no, dose_of=dose_of, booster=booster, provenance=provenance,
        product_as_read=raw.product_text, date_as_read=date_as_read, flags=flags,
    )


def normalise_page(entries: list[RawEntry], page: str, dob: dt.date, ref: dt.date, kb: Bundle) -> list[Dose]:
    doses = []
    for i, e in enumerate(entries):
        parts = split_dates(e.date_text) if e.date_certain else [e.date_text]
        if len(parts) == 1:
            doses.append(normalise_entry(e, f"{page}-{i + 1}", dob, ref, kb))
            continue
        # One box with several dates: one dose each, in order; the series numbering follows.
        for j, part in enumerate(parts):
            d = normalise_entry(e.model_copy(update={"date_text": part, "date_candidates": []}),
                                f"{page}-{i + 1}.{j + 1}", dob, ref, kb)
            d.flags.append("several-dates-in-box")
            doses.append(d)
    seen = {}
    for d in doses:
        key = (d.vaccine, d.date.model_dump_json(), d.product_as_read)
        if key in seen:
            d.flags.append("duplicate-row")
        seen[key] = d.id
    return doses


# Flags about how a date was read; replaced by "date-check-manually" when the date is not used.
DATE_FLAGS = {"year-only", "day-missing", "day-month-swapped", "digits-ambiguous", "century-ambiguous", "year-digit-missing",
              "resolved-by-sticker-expiry", "after-sticker-expiry", "date-out-of-range", "date-missing",
              "date-unreadable"}

UNCERTAIN_FLAGS = {"date-check-manually", "dose-check-manually", "day-month-swapped", "digits-ambiguous", "century-ambiguous", "date-unreadable", "date-missing", "product-unknown",
                   "product-unknown-section-used", "product-fuzzy-match", "section-mismatch", "date-out-of-range",
                   "after-sticker-expiry", "legibility-unsure", "legibility-illegible", "duplicate-row",
                   "year-digit-missing"}


def is_uncertain(d: Dose) -> bool:
    return bool(UNCERTAIN_FLAGS & set(d.flags))
