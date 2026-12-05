"""One test per schedule rule in requirements §5.2 that the golden cases B1-B5 do not pin down.
Expected values worked out by hand from the rule text, at reference date 05.12.2026 unless noted."""
import datetime as dt

from navigator.engine.models import Dose, ExactDate

from .conftest import by_vaccine, dose, run_case

D = dt.date
OLD = D(1950, 1, 1)        # 76 on the reference date
MID = D(1986, 1, 1)        # 40


def shot(i, vaccine, day, **kw):
    antigens = {"mening": ["MenACWY"]}.get(vaccine, [vaccine])
    return Dose(id=f"{vaccine}{i}", vaccine=vaccine, antigens=kw.pop("antigens", antigens), date=ExactDate(date=day), **kw)


# ------------------------------------------------------------------ influenza (D01 p.15, p.25)

def test_influenza_dose_this_season_is_up_to_date(kb):
    r = by_vaccine(run_case(kb, OLD, "ZH", [shot(1, "influenza", D(2026, 10, 20))]))["influenza"]
    assert (r.status, r.verdict, r.next_dose.date) == ("up-to-date", "nothing-due", D(2027, 10, 15))


def test_influenza_outside_window_is_not_yet(kb):
    r = by_vaccine(run_case(kb, OLD, "ZH", [], ref=D(2026, 6, 1)))["influenza"]
    assert (r.status, r.verdict, r.next_dose.date) == ("booster-due", "not-yet", D(2026, 10, 15))


def test_influenza_age_65_covered(kb):
    r = by_vaccine(run_case(kb, OLD, "ZH", []))["influenza"]
    assert (r.verdict, r.insurance, r.indication) == ("give-here", "covered", "age")


def test_influenza_contacts_not_reimbursed(kb):
    """Contacts and occupational indications are never covered by OKP (D02 p.2)."""
    r = by_vaccine(run_case(kb, MID, "ZH", [], risk_influenza="no", contact_infants="yes"))["influenza"]
    assert (r.verdict, r.insurance) == ("give-here", "not-reimbursed")
    r = by_vaccine(run_case(kb, MID, "ZH", [], risk_influenza="no", contact_infants="no",
                            contact_work_risk="yes"))["influenza"]
    assert (r.verdict, r.insurance) == ("give-here", "not-reimbursed")


# ------------------------------------------------------------------ COVID-19 (D01 p.16, p.30)

def test_covid_six_months_then_season(kb):
    """next = max(last dose + 6 months, season start): +6 months falls in the window."""
    ev = run_case(kb, OLD, "ZH", [shot(1, "covid19", D(2026, 8, 1))])
    r = by_vaccine(ev)["covid19"]
    assert (r.status, r.verdict, r.next_dose.date) == ("up-to-date", "nothing-due", D(2027, 2, 1))
    assert r.calculation and r.calculation.result == D(2027, 2, 1) and r.calculation.last_dose == D(2026, 8, 1)


def test_covid_six_months_before_season_waits_for_season(kb):
    """+6 months lands in summer: the next dose waits for 15 October."""
    r = by_vaccine(run_case(kb, OLD, "ZH", [shot(1, "covid19", D(2026, 1, 10))], ref=D(2026, 6, 1)))["covid19"]
    assert (r.status, r.next_dose.date) == ("up-to-date", D(2026, 10, 15))


def test_covid_recent_infection_counts(kb):
    r = by_vaccine(run_case(kb, OLD, "ZH", [], covid_recent="yes"))["covid19"]
    assert (r.status, r.verdict, r.next_dose.kind, r.next_dose.months) == ("up-to-date", "nothing-due", "after-event", 6)
    r = by_vaccine(run_case(kb, OLD, "ZH", [], covid_recent="no"))["covid19"]
    assert (r.verdict, r.insurance) == ("give-here", "covered")


def test_covid_under_65_without_risk_not_recommended(kb):
    r = by_vaccine(run_case(kb, MID, "ZH", [], risk_covid19="no"))["covid19"]
    assert (r.status, r.verdict) == ("not-recommended", "nothing-due")


# ------------------------------------------------------------------ TBE (D01 p.22)

def test_tbe_primary_series_intervals(kb):
    r = by_vaccine(run_case(kb, MID, "ZH", [shot(1, "tbe", D(2026, 11, 20))]))["tbe"]
    assert (r.status, r.verdict, r.next_dose.date) == ("series-in-progress", "not-yet", D(2026, 12, 20))   # 0, 1 month
    h = [shot(1, "tbe", D(2026, 7, 1)), shot(2, "tbe", D(2026, 8, 1))]
    r = by_vaccine(run_case(kb, MID, "ZH", h))["tbe"]
    assert (r.status, r.verdict, r.next_dose.date) == ("series-in-progress", "not-yet", D(2027, 1, 1))     # 6 months


def test_tbe_dose_3_waits_for_late_dose_2(kb):
    """D01 p.22: 0, 1 and 6-12 months, the 2nd-3rd interval per licence. A late dose 2 (month 5)
    must not put dose 3 one month later: 5 months after dose 2 is the shortest gap the timetable allows."""
    h = [shot(1, "tbe", D(2026, 1, 10)), shot(2, "tbe", D(2026, 6, 10))]
    r = by_vaccine(run_case(kb, MID, "ZH", h, ref=D(2026, 7, 15)))["tbe"]
    assert (r.status, r.verdict, r.next_dose.date) == ("series-in-progress", "not-yet", D(2026, 11, 10))
    assert r.calculation.result == D(2026, 11, 10) and r.calculation.last_dose == D(2026, 6, 10)
    assert (r.next_dose.kind, r.next_dose.latest) == ("range", D(2027, 1, 10))   # window ends 12 months after dose 1
    h = [shot(1, "tbe", D(2026, 1, 10)), shot(2, "tbe", D(2026, 9, 10))]        # dose 2 at month 8
    r = by_vaccine(run_case(kb, MID, "ZH", h, ref=D(2026, 10, 1)))["tbe"]
    assert (r.next_dose.kind, r.next_dose.date, r.next_dose.latest) == ("date", D(2027, 2, 10), None)


def test_tbe_booster_every_10_years(kb):
    h = [shot(i, "tbe", d) for i, d in enumerate([D(2019, 3, 1), D(2019, 4, 1), D(2020, 3, 1)])]
    r = by_vaccine(run_case(kb, MID, "ZH", h))["tbe"]
    assert (r.status, r.verdict, r.next_dose.date) == ("up-to-date", "nothing-due", D(2030, 3, 1))
    c = r.calculation
    assert (c.last_dose, c.result) == (D(2020, 3, 1), D(2030, 3, 1)) and c.cite and all(x in kb.citations for x in c.cite)


# ------------------------------------------------------------------ herpes zoster (D01 p.15, p.24)

def test_zoster_two_subunit_doses_complete(kb):
    h = [shot(1, "zoster", D(2024, 1, 1), product_kind="subunit"), shot(2, "zoster", D(2024, 3, 1), product_kind="subunit")]
    r = by_vaccine(run_case(kb, OLD, "ZH", h))["zoster"]
    assert (r.status, r.verdict) == ("up-to-date", "nothing-due")


def test_zoster_two_months_after_live_vaccine(kb):
    r = by_vaccine(run_case(kb, OLD, "ZH", [shot(1, "zoster", D(2026, 11, 1), product_kind="live")]))["zoster"]
    assert (r.status, r.verdict, r.next_dose.date) == ("due", "not-yet", D(2027, 1, 1))


def test_zoster_unclear_product_is_not_guessed(kb):
    r = by_vaccine(run_case(kb, OLD, "ZH", [shot(1, "zoster", D(2025, 1, 1))]))["zoster"]
    assert (r.status, r.verdict) == ("info-missing", "dont-know")


def test_zoster_50_to_64_needs_immunodeficiency(kb):
    dob = D(1970, 1, 1)
    r = by_vaccine(run_case(kb, dob, "ZH", []))["zoster"]
    assert r.status == "not-recommended"
    r = by_vaccine(run_case(kb, dob, "ZH", [], immunodeficient="yes"))["zoster"]
    assert (r.verdict, r.insurance) == ("doctor", "medical-order")     # the risk indication itself needs a doctor


# ------------------------------------------------------------------ diphtheria-tetanus (D01 p.14-15, D02 p.4)

def basic(dob_year):
    return [dose(i, "dtp", D(dob_year + 1, m, 1)) for i, m in enumerate((1, 3, 9))]


def test_dt_last_dose_at_16_to_24_plus_10_years(kb):
    h = basic(1990) + [dose(9, "dtp", D(2010, 6, 1))]                  # 20 at the last dose
    r = by_vaccine(run_case(kb, D(1990, 1, 1), "ZH", h, contact_infants="no"))["dtp"]
    assert (r.status, r.verdict, r.next_dose.date) == ("booster-due", "give-here", D(2020, 6, 1))
    assert r.calculation.rule == "dtp.interval-16-24" and r.calculation.result == D(2020, 6, 1)


def test_dt_last_dose_from_65_plus_10_years(kb):
    h = basic(1950) + [dose(9, "dtp", D(2017, 1, 1))]                  # 67 at the last dose
    r = by_vaccine(run_case(kb, OLD, "ZH", h, contact_infants="no"))["dtp"]
    assert (r.status, r.verdict, r.next_dose.date) == ("up-to-date", "nothing-due", D(2027, 1, 1))
    assert r.calculation.rule == "dtp.interval-65"


def test_dt_infant_contact_without_pertussis_not_reimbursed(kb):
    """dTpa for regular contact with infants < 6 months, no pertussis in 10 years; not covered (D02 p.5)."""
    h = basic(1975) + [dose(9, "dtp", D(2015, 1, 1))]
    r = by_vaccine(run_case(kb, D(1975, 6, 1), "ZH", h, contact_infants="yes"))["dtp"]
    assert (r.status, r.verdict, r.insurance, r.indication) == ("booster-due", "give-here", "not-reimbursed", "exposure")
    pa = basic(1975) + [dose(9, "dtp", D(2020, 1, 1), antigens=["d", "T", "pa"])]
    r = by_vaccine(run_case(kb, D(1975, 6, 1), "ZH", pa, contact_infants="yes"))["dtp"]
    assert r.status == "up-to-date"                                       # pertussis 6 years ago: nothing to do


def test_dt_basic_incomplete_is_doctor(kb):
    h = [dose(1, "dtp", D(2015, 1, 1))]
    r = by_vaccine(run_case(kb, MID, "ZH", h, dt_basic_complete="no"))["dtp"]
    assert (r.status, r.verdict, r.insurance) == ("catch-up", "doctor", "medical-order")


# ------------------------------------------------------------------ pneumococcal (D01 p.16, D02 p.10)

def test_pneumo_higher_valent_at_65_is_done(kb):
    r = by_vaccine(run_case(kb, OLD, "ZH", [shot(1, "pneumo", D(2022, 1, 1), valency="PCV20")]))["pneumo"]
    assert (r.status, r.verdict) == ("up-to-date", "nothing-due")


def test_pneumo_after_pcv13_extra_dose(kb):
    r = by_vaccine(run_case(kb, OLD, "ZH", [shot(1, "pneumo", D(2024, 3, 1), valency="PCV13")]))["pneumo"]
    assert (r.status, r.verdict, r.insurance) == ("booster-due", "give-here", "covered")      # given 2023-2025
    r = by_vaccine(run_case(kb, OLD, "ZH", [shot(1, "pneumo", D(2020, 3, 1), valency="PCV13")]))["pneumo"]
    assert r.insurance == "unknown" and "pneumo.extra_dose_unclear" in {w.code for w in r.warnings}
    r = by_vaccine(run_case(kb, OLD, "ZH", [shot(1, "pneumo", D(2026, 6, 1), valency="PCV15")]))["pneumo"]
    assert (r.verdict, r.next_dose.date) == ("not-yet", D(2027, 6, 1))                       # 1 year after


def test_pneumo_unknown_valency_or_higher_before_65(kb):
    r = by_vaccine(run_case(kb, OLD, "ZH", [shot(1, "pneumo", D(2020, 1, 1))]))["pneumo"]
    assert (r.status, r.verdict) == ("info-missing", "dont-know")
    r = by_vaccine(run_case(kb, OLD, "ZH", [shot(1, "pneumo", D(2012, 1, 1), valency="PCV20")]))["pneumo"]
    assert r.verdict == "dont-know"


def test_pneumo_under_65_risk_only(kb):
    r = by_vaccine(run_case(kb, MID, "ZH", [], risk_pneumo="no"))["pneumo"]
    assert r.status == "not-recommended"
    r = by_vaccine(run_case(kb, MID, "ZH", [], risk_pneumo="yes"))["pneumo"]
    assert (r.verdict, r.insurance) == ("give-here", "covered")


# ------------------------------------------------------------------ meningococcal (D01 p.25-26, D02 p.12-13)

def test_mening_teen_catch_up_covered(kb):
    r = by_vaccine(run_case(kb, D(2008, 6, 1), "ZH", []))["mening"]
    assert (r.status, r.verdict, r.insurance) == ("catch-up", "give-here", "covered")


def test_mening_catch_up_ends_at_20(kb):
    ev = run_case(kb, D(2006, 12, 5), "ZH", [])                     # 20th birthday is the reference date
    r = by_vaccine(ev)["mening"]
    assert r.status != "catch-up" and "risk_mening" in {q.id for q in ev.questions}


def test_mening_adult_risk_group_doctor_and_off_label(kb):
    r = by_vaccine(run_case(kb, MID, "ZH", [], risk_mening="yes"))["mening"]
    assert r.verdict == "doctor" and "mening.menb_off_label_25" in {w.code for w in r.warnings}
    r = by_vaccine(run_case(kb, MID, "ZH", [], risk_mening="no", mening_exposure="yes"))["mening"]
    assert (r.verdict, r.insurance) == ("give-here", "not-reimbursed")    # travel/occupational


def test_mening_acwy_booster_after_5_years(kb):
    r = by_vaccine(run_case(kb, MID, "ZH", [shot(1, "mening", D(2024, 1, 1))]))["mening"]
    assert (r.status, r.next_dose.date) == ("up-to-date", D(2029, 1, 1))


# ------------------------------------------------------------------ RSV (D05 p.6-11)

def test_rsv_single_dose_and_never_reimbursed(kb):
    r = by_vaccine(run_case(kb, OLD, "ZH", []))["rsv"]
    assert (r.verdict, r.insurance) == ("give-here", "not-reimbursed")    # 76: from 75 for everyone
    r = by_vaccine(run_case(kb, OLD, "ZH", [shot(1, "rsv", D(2024, 10, 20))]))["rsv"]
    assert (r.status, r.verdict) == ("up-to-date", "nothing-due")         # no booster recommended
    r = by_vaccine(run_case(kb, D(1958, 1, 1), "ZH", [], risk_rsv_high="no"))["rsv"]
    assert r.status == "not-recommended"                                  # 68 without high risk


def test_rsv_not_in_cantonal_list_is_doctor(kb):
    r = by_vaccine(run_case(kb, OLD, "AG", []))["rsv"]
    assert (r.verdict, r.canton_permission) == ("doctor", "not-in-list")


# ------------------------------------------------------------------ show calculation (requirements 4.3)

def test_show_calculation_dt_tbe_zoster(kb):
    """dT, TBE and shingles: last dose, rule with its source, and the result equal to the next dose shown."""
    h = basic(1975) + [dose(9, "dtp", D(2015, 1, 1))]
    h += [shot(i, "tbe", d) for i, d in enumerate([D(2019, 3, 1), D(2019, 4, 1), D(2020, 3, 1)])]
    h += [shot(1, "zoster", D(2026, 11, 1), product_kind="subunit")]
    r = by_vaccine(run_case(kb, D(1950, 6, 1), "ZH", h, contact_infants="no"))
    for v in ("dtp", "tbe", "zoster"):
        c = r[v].calculation
        assert c and c.last_dose and c.result == r[v].next_dose.date, v
        assert c.cite and all(x in kb.citations for x in c.cite), v


# ------------------------------------------------------------------ uncertain booklet entries (design §4)

def test_year_only_dose_is_tried_on_both_sides_of_the_65th_birthday(kb):
    """dT "2005", born 15.06.1940: before the 65th birthday +20 years (up to date until mid-2025),
    after it +10 years (due since 2015). Both ends of the year say "due" on 01.03.2025, a dose
    in May does not: the entry must be asked, with the birthday among the readings."""
    h = basic(1940) + [dose(9, "dtp", 2005)]
    ev = run_case(kb, D(1940, 6, 15), "ZH", h, ref=D(2025, 3, 1), contact_infants="no")
    assert by_vaccine(ev)["dtp"].verdict == "pending"
    q = next(q for q in ev.questions if q.id == "entry:d9")
    assert q.options == [D(2005, 1, 1), D(2005, 6, 14), D(2005, 6, 15), D(2005, 12, 31)]


def test_year_only_dose_inside_one_age_band_keeps_two_readings(kb):
    from navigator.engine.models import PartialDate
    from navigator.engine.pipeline import date_options
    d = dose(9, "dtp", 2005)
    assert date_options(d, D(1960, 6, 15), D(2026, 12, 5)) == [D(2005, 1, 1), D(2005, 12, 31)]   # 44 to 45
    d = d.model_copy(update={"date": PartialDate(year=1985, month=6)})
    assert date_options(d, D(1960, 6, 15), D(2026, 12, 5)) == [D(1985, 6, 1), D(1985, 6, 14), D(1985, 6, 15), D(1985, 6, 30)]


def test_age_at_dose_thresholds_are_all_band_birthdays():
    """Every age the rules compare at the day of a dose must split partial dates (pipeline.AGE_AT_DOSE_BANDS)."""
    import re
    from pathlib import Path

    from navigator.engine.pipeline import AGE_AT_DOSE_BANDS
    src = (Path(__file__).resolve().parents[1] / "navigator" / "engine" / "vaccines.py").read_text(encoding="utf-8")
    ages = {int(n) for n in re.findall(r"age_at\([^)]*\)\)? *[<>]=? *(\d+)", src)}
    ages |= {int(n) for n in re.findall(r"age_last *[<>]=? *(\d+)", src)}
    assert ages and ages <= set(AGE_AT_DOSE_BANDS), ages


def test_fifth_uncertain_entry_is_not_fixed_silently(kb):
    """Only 4 entries' readings are combined. An older decisive entry listed first in the booklet
    used to take its earliest reading without a question; now the latest 4 are combined and the
    rest are tried one by one."""
    from navigator.engine.models import CandidateDates
    h = [dose(9, "dtp", 2012)]                       # 01.01.2032 or 31.12.2032: decides the next date
    h += basic(1955)
    h += [dose(10 + i, "dtp", D(1960 + i, 1, 1)).model_copy(update={"date": CandidateDates(
          dates=[D(1960 + i, 1, i + 1), D(1960 + i, i + 1, 1)])}) for i in range(1, 5)]
    ev = run_case(kb, D(1955, 3, 1), "ZH", h, contact_infants="no")
    assert by_vaccine(ev)["dtp"].verdict == "pending"
    assert "entry:d9" in [q.id for q in ev.questions]
    r = by_vaccine(ev)["dtp"]
    assert "entry:d9" in r.pending_on
