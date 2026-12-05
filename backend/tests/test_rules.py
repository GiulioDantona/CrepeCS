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
