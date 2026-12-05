"""Dose plan (engine/plan.py): the same rules replayed, and the handout timeline built from it."""
import datetime as dt

from navigator.booklet.demo import DEMO_IDS
from navigator.engine.models import Case
from navigator.engine.pipeline import evaluate
from navigator.render.explainer import reminders
from navigator.render.handout import handout
from navigator.render.text import Renderer

from .conftest import FIRST_NO, REF, by_vaccine, dose, run_case, run_demo

D = dt.date
B2_ANSWERS = dict(risk_rsv_high="no", risk_mening="no", covid_recent="no", contact_infants="no",
                  mening_exposure="no", dt_basic_complete="yes")


def plan_of(ev, vid):
    return [p for p in ev.plan if p.vaccine == vid]


def test_b2_full_series_and_boosters(kb):
    """Neuchâtel, 67: TBE 3 doses + booster, dT booster, pneumococci at the doctor, RSV from 75."""
    ev = run_demo(kb, "B2", **B2_ANSWERS)
    tbe = plan_of(ev, "tbe")
    assert [(p.date, p.step, p.dose_no) for p in tbe] == [
        (REF, "series", 1), (D(2027, 1, 5), "series", 2), (D(2027, 6, 5), "series", 3), (D(2037, 6, 5), "booster", None)]
    assert tbe[2].latest == D(2027, 12, 5)                       # "6 – 12 Monate" (D01 p.22)
    assert [p.date for p in plan_of(ev, "dtp")][:2] == [REF, D(2036, 12, 5)]   # from 65: every 10 years
    pneumo = plan_of(ev, "pneumo")
    assert [(p.date, p.where) for p in pneumo] == [(REF, "doctor")]            # NE: not in the pharmacy list
    rsv = plan_of(ev, "rsv")
    assert [(p.date, p.where, p.trigger) for p in rsv] == [(D(2034, 8, 2), "doctor", "age")]   # 75th birthday
    assert plan_of(ev, "zoster")[0].date == D(2026, 12, 15) and plan_of(ev, "zoster")[0].dose_no == 2
    flu = plan_of(ev, "influenza")
    assert flu[0].date == REF and all(p.date.month == 10 and p.date.day == 15 for p in flu[1:])


def test_plan_starts_with_todays_verdict(kb):
    """For every demo booklet the first planned dose is what the result says today."""
    for cid in DEMO_IDS:
        ev = run_demo(kb, cid, **B2_ANSWERS)
        for r in ev.results:
            doses = plan_of(ev, r.vaccine)
            if r.verdict in ("give-here", "postpone", "doctor"):
                assert doses and doses[0].date == ev.reference_date, (cid, r.vaccine)
                assert doses[0].where == ("doctor" if r.verdict == "doctor" else "here")
            elif r.verdict in ("pending", "dont-know"):
                assert not doses, (cid, r.vaccine)
            elif r.verdict == "not-yet" and r.next_dose.date:
                assert doses[0].date == r.next_dose.date, (cid, r.vaccine)
            dates = [p.date for p in doses]
            assert dates == sorted(dates) and len(set(dates)) == len(dates), (cid, r.vaccine)


GIVEN = {"dtp": dict(antigens=["d", "T"]), "pneumo": dict(valency="PCV20"), "zoster": dict(product_kind="subunit"),
         "mening": dict(antigens=["MenACWY", "MenB"])}


def test_plan_matches_the_rules_on_each_date(kb):
    """Give the planned doses before a date: on that date the rules say this dose is due, there."""
    from navigator.booklet.demo import demo_history
    checked = 0
    for cid in ("B2", "B5"):
        ev = run_demo(kb, cid, **B2_ANSWERS)
        meta, history = demo_history(cid, REF, kb)
        later = {**FIRST_NO, **B2_ANSWERS}
        for vid in {p.vaccine for p in ev.plan}:
            doses = plan_of(ev, vid)
            for i, p in enumerate(doses[:4]):
                if p.date == REF:
                    continue
                given = [dose(100 + k, vid, q.date, **GIVEN.get(vid, {})) for k, q in enumerate(doses[:i])]
                case = Case(dob=meta["dob"], canton=meta["canton"], reference_date=p.date,
                            history=history + given, facts=later)
                r = by_vaccine(evaluate(case, kb))[vid]
                assert r.verdict == ("doctor" if p.where == "doctor" else "give-here"), (cid, vid, p.date, r.verdict)
                checked += 1
    assert checked >= 15


def test_today_only_without_booklet(kb):
    ev = run_case(kb, D(1960, 1, 1), "ZH", "no-booklet")
    assert ev.plan and all(p.date == REF for p in ev.plan)


def test_open_question_is_not_planned(kb):
    """dT with 2 documented doses waits for 'basic immunisation complete?': no plan yet."""
    ev = run_case(kb, D(1960, 1, 1), "ZH", [dose(1, "dtp", D(1990, 1, 1)), dose(2, "dtp", D(2000, 1, 1))])
    assert by_vaccine(ev)["dtp"].verdict == "pending" and not plan_of(ev, "dtp")


def test_tbe_dose_3_is_a_window(kb):
    h = [dose(1, "tbe", D(2026, 10, 1)), dose(2, "tbe", D(2026, 11, 1))]
    nd = by_vaccine(run_case(kb, D(1980, 1, 1), "ZH", h))["tbe"].next_dose
    assert (nd.kind, nd.date, nd.latest) == ("range", D(2027, 4, 1), D(2027, 10, 1))


def test_handout_timeline_lanes(kb):
    ev = run_demo(kb, "B2", **B2_ANSWERS)
    from navigator.booklet.demo import demo_history
    meta, history = demo_history("B2", REF, kb)
    case = Case(dob=meta["dob"], canton=meta["canton"], reference_date=REF, history=history,
                facts={**FIRST_NO, **B2_ANSWERS})
    data = handout(ev, Renderer(kb, "en"), case)
    now, *later = data["timeline"]
    assert now["when"] == "Now" and [e["name"] for e in now["doctor"]] == ["Pneumococci"]
    assert {"name": "Tick-borne encephalitis", "dose": 1, "of": 3} in now["here"]
    assert "Pneumococci" not in [e["name"] for e in now["here"]]
    tbe = [e for s in data["timeline"] for e in s["here"] if e["name"] == "Tick-borne encephalitis"]
    assert [(e.get("dose"), e.get("booster")) for e in tbe] == [(1, None), (2, None), (3, None), (None, True)]
    assert data["timeline_yearly"] == {"names": "Flu, Covid-19", "date": "15.10."}
    assert data["timeline_note"] and data["timeline_note_source"].startswith("Schweizerischer Impfplan 2026")
    assert len([s for s in later if "Flu" in [e["name"] for e in s["here"]]]) == 1   # later seasons: the note


def test_reminders_follow_the_plan(kb):
    ev = run_demo(kb, "B2", **B2_ANSWERS)
    rem = reminders(Renderer(kb, "en"), ev)
    dates = {(x["vaccine"], x["ics"]["date"]) for x in rem}
    assert {("tbe", "2027-01-05"), ("tbe", "2027-06-05"), ("zoster", "2026-12-15"), ("rsv", "2034-08-02")} <= dates
    assert sum(x["vaccine"] == "influenza" for x in rem) == 1
