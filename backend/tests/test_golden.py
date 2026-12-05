"""Golden cases B1-B5 (fictional booklets) at reference date 05.12.2026, plus edge cases
from design §9. Expected values were worked out by hand from D01-D05 and the cantonal table."""
import datetime as dt

from navigator.engine.models import Dose, ExactDate

from .conftest import REF, by_vaccine, dose, run_case, run_demo

D = dt.date


def qids(ev):
    return {q.id for q in ev.questions}


def codes(r):
    return {x.code for x in r.reasons + r.warnings + r.doctor_reasons}


# ------------------------------------------------------------------ B1 Meier, ZH, born 14.03.1992

def test_b1_base(kb):
    ev = run_demo(kb, "B1")
    r = by_vaccine(ev)
    assert ev.age == 34
    assert (r["dtp"].status, r["dtp"].verdict, r["dtp"].next_dose.date) == ("up-to-date", "nothing-due", D(2037, 5, 22))
    assert (r["tbe"].status, r["tbe"].verdict, r["tbe"].insurance) == ("booster-due", "give-here", "covered")
    assert "entry.no_effect" in codes(r["tbe"])            # 19/1.16: 19.01 or 19.11.2016, booster due either way
    assert not any(q.kind == "entry" for q in ev.questions)
    assert r["zoster"].status == "not-recommended" and r["zoster"].verdict == "nothing-due"
    for v in ("influenza", "covid19", "pneumo", "mening", "rsv"):
        assert r[v].verdict == "pending", v
    assert {"risk_influenza", "risk_covid19", "risk_pneumo", "risk_mening", "risk_rsv_very_high"} <= qids(ev)
    assert any(w.code == "bonus.live_vaccines" for w in ev.general_warnings)
    assert {b.vaccine for b in ev.bonus} == {"mmr", "hepb"}


def test_b1_all_no(kb):
    no = {k: "no" for k in ("risk_influenza", "risk_covid19", "risk_pneumo", "risk_mening", "risk_rsv_very_high",
                            "contact_infants", "contact_work_risk", "mening_exposure")}
    ev = run_demo(kb, "B1", **no)
    r = by_vaccine(ev)
    assert ev.questions == []
    for v in ("influenza", "covid19", "pneumo", "mening", "rsv", "zoster"):
        assert (r[v].status, r[v].verdict) == ("not-recommended", "nothing-due"), v
    assert r["tbe"].verdict == "give-here"


def test_b1_fever_gate_only_affects_due(kb):
    r = by_vaccine(run_demo(kb, "B1", fever="yes"))
    assert r["dtp"].verdict == "nothing-due"               # review fix: nothing due stays nothing due
    assert r["tbe"].verdict == "postpone"


def test_b1_influenza_on_request(kb):
    from navigator.booklet.demo import demo_history
    from navigator.engine.models import Case
    from navigator.engine.pipeline import evaluate
    meta, h = demo_history("B1", REF, kb)
    ev = evaluate(Case(dob=meta["dob"], canton="ZH", reference_date=REF, history=h, requested=["influenza"],
                       facts={"pregnant": "no", "immunodeficient": "no", "autoimmune": "no", "contraindication": "no",
                              "post_exposure": "no", "fever": "no", "risk_influenza": "no", "contact_infants": "no",
                              "contact_work_risk": "no"}), kb)
    first = ev.results[0]
    assert first.vaccine == "influenza" and first.requested
    assert (first.status, first.verdict, first.insurance) == ("on-request", "give-here", "not-reimbursed")


# ------------------------------------------------------------------ B2 Rochat, NE, born 02.08.1959

def test_b2(kb):
    ev = run_demo(kb, "B2")
    r = by_vaccine(ev)
    assert ev.age == 67
    assert r["dtp"].verdict == "pending" and "dt_basic_complete" in qids(ev)
    assert "dtp.reported_not_counted" in codes(r["dtp"])   # 1977 "recopié" = transcribed
    assert (r["zoster"].status, r["zoster"].verdict, r["zoster"].next_dose.date) == ("series-in-progress", "not-yet", D(2026, 12, 15))
    assert r["influenza"].verdict == "give-here" and r["influenza"].insurance == "covered"
    assert r["tbe"].verdict == "give-here" and r["tbe"].dose_kind == "first"
    assert (r["pneumo"].verdict, r["pneumo"].permission, r["pneumo"].insurance) == ("doctor", "doctor", "covered")
    assert r["covid19"].verdict == "pending" and "covid_recent" in qids(ev)
    assert "risk_rsv_high" in qids(ev)


def test_b2_answered(kb):
    r = by_vaccine(run_demo(kb, "B2", dt_basic_complete="yes", contact_infants="no", covid_recent="no",
                            risk_rsv_high="yes", risk_mening="no", mening_exposure="no"))
    assert (r["dtp"].status, r["dtp"].verdict, r["dtp"].next_dose.date) == ("booster-due", "give-here", D(2024, 9, 7))
    assert r["covid19"].verdict == "give-here"
    assert (r["rsv"].verdict, r["rsv"].insurance) == ("doctor", "not-reimbursed")   # NE: RSV not in list
    assert r["mening"].verdict == "nothing-due"


# ------------------------------------------------------------------ B3 Zbinden-Gerber, BE, born 11.06.1948

def test_b3(kb):
    ev = run_demo(kb, "B3")
    r = by_vaccine(ev)
    assert ev.age == 78
    assert r["dtp"].verdict == "pending" and "dt_basic_complete" in qids(ev)   # "lt. Pat." not counted
    assert (r["tbe"].verdict, r["tbe"].next_dose.date) == ("give-here", D(2018, 5, 20))
    assert r["influenza"].verdict == "give-here"
    assert (r["pneumo"].verdict, r["pneumo"].insurance) == ("give-here", "covered")   # PPV23 only -> PCV
    assert r["zoster"].status == "up-to-date"
    assert (r["rsv"].verdict, r["rsv"].insurance) == ("give-here", "not-reimbursed")


def test_b3_basic_immunisation(kb):
    r = by_vaccine(run_demo(kb, "B3", dt_basic_complete="yes", contact_infants="no"))
    assert (r["dtp"].status, r["dtp"].verdict, r["dtp"].next_dose.date) == ("up-to-date", "nothing-due", D(2030, 3, 16))
    r = by_vaccine(run_demo(kb, "B3", dt_basic_complete="unknown"))
    assert (r["dtp"].verdict, r["dtp"].insurance) == ("doctor", "medical-order")


# ------------------------------------------------------------------ B4 Furrer, VS, born 23.01.1981

def test_b4(kb):
    ev = run_demo(kb, "B4")
    r = by_vaccine(ev)
    assert ev.age == 45
    assert (r["dtp"].verdict, r["dtp"].next_dose.date) == ("give-here", D(2026, 9, 14))
    assert (r["tbe"].status, r["tbe"].verdict) == ("catch-up", "give-here")        # dose 3 overdue, no restart
    assert "tbe.series_complete" in codes(r["tbe"])
    assert "dt_basic_complete" not in qids(ev)
    assert {b.vaccine for b in ev.bonus} >= {"hepab", "unknown"}


def test_b4_pregnant_and_injury(kb):
    r = by_vaccine(run_demo(kb, "B4", pregnant="yes"))
    assert (r["dtp"].verdict, r["dtp"].insurance) == ("doctor", "medical-order")
    r = by_vaccine(run_demo(kb, "B4", post_exposure="yes"))
    assert r["dtp"].verdict == "dont-know" and "conflict.tetanus_injury" in codes(r["dtp"])
    assert r["tbe"].verdict == "doctor"


# ------------------------------------------------------------------ B5 Morand, VD, born 30.09.2007

def test_b5(kb):
    ev = run_demo(kb, "B5")
    r = by_vaccine(ev)
    assert ev.age == 19
    assert (r["dtp"].status, r["dtp"].next_dose.date) == ("up-to-date", D(2032, 9, 30))   # last dose at 11 -> age 25
    assert "decision.dt_before_16" in codes(r["dtp"])
    assert (r["mening"].status, r["mening"].verdict, r["mening"].insurance) == ("catch-up", "doctor", "covered")
    assert "mening.menb_dose2_due" in codes(r["mening"])
    assert r["tbe"].verdict == "give-here"


# ------------------------------------------------------------------ edge cases

def test_under_16(kb):
    ev = run_case(kb, D(2012, 1, 1), "ZH", [])
    assert ev.under_16
    assert all(r.verdict == "doctor" for r in ev.results)
    assert ev.questions == []


def test_follow_up_only_canton(kb):
    # GR pneumococcal: follow-up doses only. 70 years old.
    ev = run_case(kb, D(1956, 1, 1), "GR", [])
    r = by_vaccine(ev)["pneumo"]
    assert r.dose_kind == "first" and r.verdict == "doctor"
    ppv = [Dose(id="p1", vaccine="pneumo", antigens=["Pnc"], valency="PPV23", date=ExactDate(date=D(2020, 1, 1)))]
    r = by_vaccine(run_case(kb, D(1956, 1, 1), "GR", ppv))["pneumo"]
    assert r.dose_kind == "follow-up" and r.verdict == "give-here"


def test_b5_dt_booster_vd_follow_up_allowed(kb):
    # VD dT is "follow-up doses only": a booster is a follow-up dose -> allowed.
    h = [dose(i, "dtp", d) for i, d in enumerate([D(1990, 1, 1), D(1990, 3, 1), D(1991, 1, 1), D(2000, 1, 1)])]
    r = by_vaccine(run_case(kb, D(1975, 6, 1), "VD", h, contact_infants="no"))["dtp"]
    assert (r.status, r.permission, r.verdict) == ("booster-due", "follow-up-only", "give-here")


def test_ne_zoster_from_65(kb):
    r = by_vaccine(run_case(kb, D(1961, 12, 5), "NE", []))["zoster"]   # 65 on the reference date
    assert r.verdict == "give-here"
    r = by_vaccine(run_case(kb, D(1961, 12, 6), "NE", []))["zoster"]   # one day short
    assert r.status == "not-recommended"


def test_autoimmune_canton(kb):
    r = by_vaccine(run_case(kb, D(1980, 1, 1), "AR", [], autoimmune="yes"))["tbe"]
    assert r.verdict == "doctor"
    r = by_vaccine(run_case(kb, D(1980, 1, 1), "BE", [], autoimmune="yes"))["tbe"]
    assert r.verdict == "give-here"


def test_fr_polio_warning(kb):
    h = [dose(i, "dtp", d) for i, d in enumerate([D(1990, 1, 1), D(1990, 3, 1), D(1991, 1, 1), D(2000, 1, 1)])]
    r = by_vaccine(run_case(kb, D(1975, 6, 1), "FR", h, contact_infants="no"))["dtp"]
    assert "canton.no_polio_combo" in codes(r)


def test_no_booklet(kb):
    ev = run_case(kb, D(1950, 1, 1), "ZH", "no-booklet")
    r = by_vaccine(ev)
    for v in ("influenza", "tbe", "pneumo", "zoster", "rsv"):
        assert (r[v].verdict, r[v].insurance) == ("doctor", "medical-order"), v
    assert any(w.code == "national.no_booklet_general" for w in ev.general_warnings)


def test_ticino_tbe_asks_risk_area(kb):
    ev = run_case(kb, D(1980, 1, 1), "TI", [])
    assert "tbe_risk_area" in qids(ev)
    r = by_vaccine(run_case(kb, D(1980, 1, 1), "TI", [], tbe_risk_area="no"))["tbe"]
    assert r.status == "not-recommended"


def test_year_only_dates_are_partial(kb):
    ev = run_demo(kb, "B4")       # "1996 dT" does not change the result: no question
    assert not any(q.kind == "entry" for q in ev.questions)


def test_decisive_uncertain_entry_is_asked(kb):
    # A TBE booster whose year is either 2016 (due) or 2018 (not yet): ask.
    from navigator.engine.models import CandidateDates
    h = [Dose(id=f"t{i}", vaccine="tbe", antigens=["TBE"], date=ExactDate(date=d)) for i, d in
         enumerate([D(2005, 1, 1), D(2005, 2, 1), D(2005, 8, 1)])]
    h.append(Dose(id="t9", vaccine="tbe", antigens=["TBE"], date=CandidateDates(dates=[D(2016, 3, 1), D(2018, 3, 1)])))
    ev = run_case(kb, D(1980, 1, 1), "ZH", h)
    assert "entry:t9" in qids(ev)
    assert by_vaccine(ev)["tbe"].verdict == "pending"
