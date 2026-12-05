import datetime as dt

from navigator.booklet.demo import demo_history
from navigator.booklet.normalise import normalise_entry, parse_date
from navigator.booklet.schema import RawEntry
from navigator.engine.models import CandidateDates, ExactDate, PartialDate

REF = dt.date(2026, 12, 5)


def test_parse_dates():
    dob = dt.date(1959, 8, 2)
    assert parse_date("1977", dob, REF)[0] == PartialDate(year=1977)
    assert parse_date("?.06.2013", dob, REF)[0] == PartialDate(year=2013, month=6)
    assert parse_date("14.5.84", dob, REF)[0] == ExactDate(date=dt.date(1984, 5, 14))
    assert parse_date("03.11.2025", dob, REF)[0] == ExactDate(date=dt.date(2025, 11, 3))
    # born 1920: "12.4.21" could be 1921 or 2021
    d, flags = parse_date("12.4.21", dt.date(1920, 1, 1), REF)
    assert isinstance(d, CandidateDates) and "century-ambiguous" in flags


def test_provenance_and_products(kb):
    e = normalise_entry(RawEntry(section="Tetanus", date_text="1968", product_text="Tetanus", annotations="lt. Pat."),
                        "x", dt.date(1948, 6, 11), REF, kb)
    assert e.provenance == "patient-reported" and e.vaccine == "dtp" and e.antigens == ["T"]
    e = normalise_entry(RawEntry(section="Diphtérie", date_text="1977", product_text="rappel Tétanos", annotations="(recopié)"),
                        "x", dt.date(1959, 8, 2), REF, kb)
    assert e.provenance == "transcribed"
    e = normalise_entry(RawEntry(section="Pneumokokken", date_text="09.10.2013", product_text="Pneumovax 23"),
                        "x", dt.date(1948, 6, 11), REF, kb)
    assert e.valency == "PPV23"


def test_sticker_expiry_resolves_year(kb):
    _, doses = demo_history("B1", REF, kb)
    first_tbe = next(d for d in doses if d.vaccine == "tbe")
    assert first_tbe.date == ExactDate(date=dt.date(2015, 4, 3))
    assert "resolved-by-sticker-expiry" in first_tbe.flags


def test_section_mismatch_flagged(kb):
    e = normalise_entry(RawEntry(section="Pneumokokken", date_text="01.01.2020", product_text="Boostrix"),
                        "x", dt.date(1950, 1, 1), REF, kb)
    assert "section-mismatch" in e.flags


def test_uncertain_date_and_dose_are_left_for_the_pharmacist(kb):
    """Accuracy rule: a reading the model is not highly sure of is never used as a value."""
    from navigator.booklet.normalise import is_uncertain
    from navigator.engine.models import UnknownDate

    dob = dt.date(1992, 3, 14)
    e = normalise_entry(RawEntry(section="FSME", date_text="19/1.16", date_certain=False,
                                 date_candidates=["19.01.2016", "19.11.2016"], product_text="FSME Immun",
                                 dose_text="3/3", dose_certain=False), "x", dob, REF, kb)
    assert e.date == UnknownDate() and e.dose_no is None
    assert "date-check-manually" in e.flags and "dose-check-manually" in e.flags
    assert "digits-ambiguous" not in e.flags and is_uncertain(e)
    assert e.date_as_read == "19/1.16 (19.01.2016 / 19.11.2016)"      # a hint only, not a date
    # Unreadable digits and illegible rows: also entered by hand.
    e = normalise_entry(RawEntry(section="FSME", date_text="1x.0?.2016", product_text="FSME Immun"), "x", dob, REF, kb)
    assert e.date == UnknownDate() and "date-check-manually" in e.flags
    e = normalise_entry(RawEntry(section="FSME", date_text="19.01.2016", legibility="illegible", product_text="FSME"),
                        "x", dob, REF, kb)
    assert e.date == UnknownDate() and "date-check-manually" in e.flags
    # A certain reading is used as before.
    e = normalise_entry(RawEntry(section="FSME", date_text="19.01.2016", product_text="FSME Immun", dose_text="3/3"),
                        "x", dob, REF, kb)
    assert e.date == ExactDate(date=dt.date(2016, 1, 19)) and e.dose_no == 3 and e.date_as_read == "19.01.2016"
