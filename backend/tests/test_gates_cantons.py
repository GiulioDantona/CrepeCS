"""Gates (requirements 1.2 A/B), cantonal permission and warnings (4.5), requested ordering (1.1)."""
import datetime as dt
import random

from navigator.engine.models import FIRST_FORM_FACTS, FOLLOW_UP_FACTS, VACCINES

from .conftest import by_vaccine, run_case
from .test_invariants import TRI, random_case

D = dt.date
OLD = D(1950, 1, 1)
BLOCKING = ("pregnant", "immunodeficient", "contraindication", "post_exposure", "fever")


def test_give_here_only_when_every_gate_is_no(kb):
    """A yes or "don't know" on any gate never leaves a vaccine at "give here" (autoimmune only where
    the canton excludes it). Random cases plus every gate on its own for a 76-year-old with no record."""
    rng = random.Random(11)
    for _ in range(150):
        dob, canton, history, facts = random_case(rng)
        facts.update({f: rng.choice(TRI) for f in FOLLOW_UP_FACTS})
        ev = run_case(kb, dob, canton, history, **facts)
        excludes = kb.canton_general[canton].get("flags", {}).get("excludes") or []
        open_gates = [f for f in BLOCKING if facts[f] != "no"] + \
                     (["autoimmune"] if "autoimmune" in excludes and facts["autoimmune"] != "no" else [])
        if open_gates:
            assert not any(r.verdict == "give-here" for r in ev.results), (canton, open_gates)
    for gate in BLOCKING:
        for answer in ("yes", "unknown"):
            ev = run_case(kb, OLD, "ZH", [], **{gate: answer})
            assert not any(r.verdict == "give-here" for r in ev.results), (gate, answer)


def test_gate_levels(kb):
    expect = {"pregnant": "doctor", "immunodeficient": "doctor", "contraindication": "doctor", "fever": "postpone"}
    for gate, verdict in expect.items():
        r = by_vaccine(run_case(kb, OLD, "ZH", [], **{gate: "yes"}))["influenza"]
        assert r.verdict == verdict, gate
    r = by_vaccine(run_case(kb, OLD, "ZH", [], post_exposure="yes"))["influenza"]
    assert (r.verdict, r.insurance) == ("doctor", "medical-order")
    r = by_vaccine(run_case(kb, OLD, "ZH", [], fever="unknown"))["influenza"]
    assert r.verdict == "dont-know"


def test_under_16_boundary(kb):
    ev = run_case(kb, D(2010, 12, 6), "ZH", [])           # 16th birthday is tomorrow
    assert ev.age == 15 and ev.under_16 and all(r.verdict == "doctor" for r in ev.results)
    ev = run_case(kb, D(2010, 12, 5), "ZH", [])           # 16 today
    assert ev.age == 16 and not ev.under_16 and any(r.verdict != "doctor" for r in ev.results)


def test_always_eight_vaccines_requested_first(kb):
    ev = run_case(kb, D(1986, 1, 1), "ZH", [], requested=["rsv", "tbe"])
    assert sorted(r.vaccine for r in ev.results) == sorted(VACCINES)
    assert {r.vaccine for r in ev.results[:2]} == {"rsv", "tbe"} and all(r.requested for r in ev.results[:2])
    assert not any(r.requested for r in ev.results[2:])


# ------------------------------------------------------------------ cantonal table

def test_autoimmune_excluded_in_ar_sg_zh_only(kb):
    excl = {c for c, g in kb.canton_general.items() if "autoimmune" in ((g.get("flags") or {}).get("excludes") or [])}
    assert excl == {"AR", "SG", "ZH"}
    for c in sorted(kb.canton_general):
        r = by_vaccine(run_case(kb, D(1980, 1, 1), c, [], autoimmune="yes", tbe_risk_area="yes"))["tbe"]
        assert (r.verdict == "doctor") == (c in excl), c


def test_rsv_not_allowed_in_15_cantons(kb):
    no = {c for c in kb.canton_general if kb.canton_rule(c, "rsv")["permission"] == "not-in-list"}
    assert len(no) == 15 and len(kb.canton_general) == 26


def test_pre2027_reimbursement_is_a_warning_only(kb):
    """GE and TI pre-2027 statements on payment: shown as a warning; OKP follows KLV 2027 (requirements 4.5)."""
    for c in ("GE", "TI"):
        r = by_vaccine(run_case(kb, OLD, c, []))["influenza"]
        assert "canton.pre2027_reimbursement" in {w.code for w in r.warnings}, c
        assert r.insurance == "covered", c
    r = by_vaccine(run_case(kb, OLD, "ZH", []))["influenza"]
    assert "canton.pre2027_reimbursement" not in {w.code for w in r.warnings}


def test_old_or_pharmasuisse_rows_warn(kb):
    r = by_vaccine(run_case(kb, OLD, "VD", []))["influenza"]
    assert "canton.row_pharmasuisse-only" in {w.code for w in r.warnings}
    r = by_vaccine(run_case(kb, OLD, "SG", []))["influenza"]
    assert "canton.row_older-cantonal-text" in {w.code for w in r.warnings}
    r = by_vaccine(run_case(kb, OLD, "ZH", []))["influenza"]
    assert not any(w.code.startswith("canton.row_") for w in r.warnings)


def test_healthy_only_canton_with_risk_indication(kb):
    """Cantons that allow pharmacy vaccination for healthy people only: a risk indication is open."""
    r = by_vaccine(run_case(kb, D(1986, 1, 1), "BE", [], risk_influenza="yes"))["influenza"]
    assert r.verdict == "dont-know" and "canton.healthy_only" in {x.code for x in r.reasons}
    r = by_vaccine(run_case(kb, D(1986, 1, 1), "BS", [], risk_influenza="yes"))["influenza"]
    assert r.verdict == "give-here"


def test_reference_date_never_changes_the_legal_regime(kb):
    """2026 or 2027 reference date: OKP answers come from the 2027 rules either way."""
    assert "2027" in kb.data["legal_regime"]
    a = by_vaccine(run_case(kb, D(1949, 1, 1), "ZH", [], ref=D(2026, 11, 1)))
    b = by_vaccine(run_case(kb, D(1949, 1, 1), "ZH", [], ref=D(2027, 11, 1)))
    for v in VACCINES:
        assert a[v].insurance == b[v].insurance, v


def test_first_form_facts_match_requirements():
    assert FIRST_FORM_FACTS == ("pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure", "fever")
