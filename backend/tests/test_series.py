"""Smarter booklet reading: month words, swapped day and month, several dates in one box,
dose markings, and the series numbering shown in the booklet review (booklet/series.py)."""
import datetime as dt

import pytest

from navigator.booklet.demo import demo_history
from navigator.booklet.normalise import dose_marking, normalise_page, parse_date
from navigator.booklet.schema import RawEntry
from navigator.booklet.series import series_labels
from navigator.engine.models import Dose, ExactDate, PartialDate, UnknownDate

REF = dt.date(2026, 12, 5)
DOB = dt.date(1960, 5, 1)


@pytest.mark.parametrize("text, day", [
    ("3. April 2015", dt.date(2015, 4, 3)),
    ("1er avril 15", dt.date(2015, 4, 1)),
    ("3 apr. 2015", dt.date(2015, 4, 3)),
    ("April 3, 2015", dt.date(2015, 4, 3)),
    ("12 marzo 2010", dt.date(2010, 3, 12)),
    ("3. Mai 15", dt.date(2015, 5, 3)),
    ("3 Dez. 2020", dt.date(2020, 12, 3)),
    ("3.IV.2015", dt.date(2015, 4, 3)),          # Roman month
    ("2015-04-03", dt.date(2015, 4, 3)),         # year first
])
def test_month_words_roman_and_iso(text, day):
    d, flags = parse_date(text, DOB, REF)
    assert d == ExactDate(date=day) and "day-month-swapped" not in flags


def test_month_word_without_day_is_partial():
    assert parse_date("avril 2015", DOB, REF)[0] == PartialDate(year=2015, month=4)
    assert parse_date("Juni 2015", DOB, REF)[0] == PartialDate(year=2015, month=6)


def test_day_and_month_swapped_only_when_nothing_else_fits():
    d, flags = parse_date("4.15.2016", DOB, REF)                  # month 15 cannot exist
    assert d == ExactDate(date=dt.date(2016, 4, 15)) and "day-month-swapped" in flags
    d, flags = parse_date("5.4.2016", DOB, REF)                   # both readings exist: as written
    assert d == ExactDate(date=dt.date(2016, 4, 5)) and "day-month-swapped" not in flags
    assert parse_date("13.14.2015", DOB, REF)[0] == UnknownDate()  # neither reading exists
    assert parse_date("31.02.2015", DOB, REF)[0] == UnknownDate()


def test_swapped_date_is_flagged_for_the_pharmacist(kb):
    from navigator.booklet.normalise import is_uncertain
    [d] = normalise_page([RawEntry(section="FSME", date_text="4.15.2016", product_text="Encepur")], "p", DOB, REF, kb)
    assert d.date == ExactDate(date=dt.date(2016, 4, 15)) and is_uncertain(d)


@pytest.mark.parametrize("text, expected", [
    ("1/3", (1, 3, False)), ("2. Dosis", (2, None, False)), ("1re dose", (1, None, False)),
    ("dose 2", (2, None, False)), ("2ª dose", (2, None, False)), ("zweite Dosis", (2, None, False)),
    ("seconda dose", (2, None, False)), ("3e dose", (3, None, False)),
    ("Booster", (None, None, True)), ("Rappel", (None, None, True)), ("Auffrischung", (None, None, True)),
    ("2x", (None, None, False)),
])
def test_dose_markings(text, expected):
    assert dose_marking(text) == expected


def test_several_dates_in_one_box_become_one_dose_each(kb):
    rows = [RawEntry(section="FSME / Zecken", date_text="12.3.15 / 14.4.15 / 20.10.15", product_text="FSME-Immun")]
    doses = normalise_page(rows, "p1", DOB, REF, kb)
    assert [d.date for d in doses] == [ExactDate(date=dt.date(2015, 3, 12)), ExactDate(date=dt.date(2015, 4, 14)),
                                       ExactDate(date=dt.date(2015, 10, 20))]
    assert all("several-dates-in-box" in d.flags for d in doses) and len({d.id for d in doses}) == 3
    labels = {x["id"]: (x["n"], x["of"]) for x in series_labels(doses)}
    assert [labels[d.id] for d in doses] == [(1, 3), (2, 3), (3, 3)]


def _dose(i, vaccine, day, **kw):
    return Dose(id=i, vaccine=vaccine, antigens=kw.pop("antigens", [vaccine]), date=ExactDate(date=day), **kw)


def _labels(doses):
    out = {x["id"]: x for x in series_labels(doses)}
    return [out.get(d.id) for d in doses]


def test_tbe_series_then_boosters():
    doses = [_dose("a", "tbe", dt.date(2015, 4, 3)), _dose("b", "tbe", dt.date(2015, 5, 8)),
             _dose("c", "tbe", dt.date(2016, 1, 19)), _dose("d", "tbe", dt.date(2026, 1, 10))]
    a, b, c, d = _labels(doses)
    assert (a["n"], b["n"], c["n"]) == (1, 2, 3) and a["of"] == 3 and a["source"] == "dates"
    assert d["booster"] and d["n"] is None             # after the complete series: a booster


def test_interrupted_tbe_series_continues_and_is_marked_late():
    """D01 p.21: an interrupted series is not restarted. Outside 0, 1, 6-12 months: late."""
    a, b = _labels([_dose("a", "tbe", dt.date(2010, 4, 1)), _dose("b", "tbe", dt.date(2014, 4, 1))])
    assert a["n"] == 1 and b["n"] == 2 and b["late"] and "D01-p21-no-restart" in b["cite"]


def test_written_number_wins_and_counting_continues():
    doses = [_dose("a", "tbe", dt.date(2020, 1, 1), dose_no=2), _dose("b", "tbe", dt.date(2020, 8, 1))]
    a, b = _labels(doses)
    assert (a["n"], a["source"]) == (2, "read") and (b["n"], b["source"]) == (3, "dates")


def test_written_booster_completes_the_series():
    doses = [_dose("a", "dtp", dt.date(1977, 1, 1), booster=True), _dose("b", "dtp", dt.date(1984, 5, 14))]
    a, b = _labels(doses)
    assert a["booster"] and a["source"] == "read" and b["booster"] and b["source"] == "dates"


def test_lone_dt_doses_get_no_number():
    """Adult dT boosters without the childhood series in the booklet: no guessed dose number."""
    doses = [_dose("a", "dtp", dt.date(1984, 5, 14)), _dose("b", "dtp", dt.date(2004, 9, 7))]
    assert _labels(doses) == [None, None]


def test_no_series_for_seasonal_and_live_zoster():
    doses = [_dose("f", "influenza", dt.date(2024, 10, 1)), _dose("g", "influenza", dt.date(2025, 10, 1)),
             _dose("z", "zoster", dt.date(2015, 1, 1), product_kind="live")]
    assert _labels(doses) == [None, None, None]


def test_demo_booklets_are_numbered(kb):
    _, doses = demo_history("B3", REF, kb)
    labels = {x["id"]: x for x in series_labels(doses)}
    tbe = sorted((d for d in doses if d.vaccine == "tbe"), key=lambda d: d.date.date)
    assert [labels[d.id]["n"] for d in tbe[:3]] == [1, 2, 3] and labels[tbe[3].id]["booster"]
    zoster = sorted((d for d in doses if d.vaccine == "zoster"), key=lambda d: d.date.date)
    assert [(labels[d.id]["n"], labels[d.id]["of"]) for d in zoster] == [(1, 2), (2, 2)]


def test_evaluate_returns_the_numbering(kb):
    from fastapi.testclient import TestClient
    from navigator.api import app

    c = TestClient(app)
    demo = c.get("/api/demo/B1?reference_date=2026-12-05").json()
    case = {"dob": demo["dob"], "canton": demo["canton"], "reference_date": "2026-12-05", "history": demo["doses"]}
    ev = c.post("/api/evaluate", json={"case": case, "lang": "en"}).json()
    assert any(x["n"] == 3 and x["of"] == 3 for x in ev["series"])
    ev = c.post("/api/evaluate", json={"case": {**case, "history": "no-booklet"}, "lang": "en"}).json()
    assert ev["series"] == []
