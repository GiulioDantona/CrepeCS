"""Property-style checks over many generated cases (seeded, no extra dependency)."""
import datetime as dt
import random

from navigator.engine.models import VACCINES, Dose, ExactDate

from .conftest import REF, by_vaccine, run_case

CANTONS = ["AG", "AI", "AR", "BE", "BL", "BS", "FR", "GE", "GL", "GR", "JU", "LU", "NE", "NW", "OW", "SG", "SH",
           "SO", "SZ", "TG", "TI", "UR", "VD", "VS", "ZG", "ZH"]
TRI = ["yes", "no", "unknown"]


def random_case(rng):
    dob = REF - dt.timedelta(days=rng.randint(10 * 365, 95 * 365))
    history = []
    for i in range(rng.randint(0, 8)):
        vac = rng.choice(VACCINES)
        day = dob + dt.timedelta(days=rng.randint(30, max(31, (REF - dob).days - 1)))
        antigens = {"dtp": ["d", "T"], "mening": [rng.choice(["MenACWY", "MenB"])]}.get(vac, [vac])
        history.append(Dose(id=f"r{i}", vaccine=vac, antigens=antigens, date=ExactDate(date=day),
                            valency=rng.choice(["PCV13", "PCV20", "PPV23"]) if vac == "pneumo" else None,
                            product_kind=rng.choice(["subunit", "live"]) if vac == "zoster" else None))
    facts = {f: rng.choice(TRI) for f in ("pregnant", "immunodeficient", "autoimmune", "contraindication",
                                         "post_exposure", "fever")}
    return dob, rng.choice(CANTONS), history, facts


def test_invariants(kb):
    rng = random.Random(2026)
    for _ in range(150):
        dob, canton, history, facts = random_case(rng)
        ev = run_case(kb, dob, canton, history, **facts)
        for r in ev.results:
            if ev.under_16:
                assert r.verdict == "doctor"
            if r.verdict == "nothing-due":
                assert r.status in ("up-to-date", "not-recommended")
            if r.verdict == "not-yet":
                assert r.next_dose.kind in ("date", "after-event")
            if r.verdict == "give-here":
                assert r.permission != "doctor"
            for f in r.fired:
                assert f.cite, f.rule
                assert all(c in kb.citations for c in f.cite), f
            for x in r.reasons + r.warnings + r.doctor_reasons:
                assert all(c in kb.citations for c in x.cite), x


def test_tetanus_only_dose_counts(kb):
    h = [Dose(id=f"t{i}", vaccine="dtp", antigens=["T"], date=ExactDate(date=d))
         for i, d in enumerate([dt.date(1990, 1, 1), dt.date(1990, 3, 1), dt.date(1991, 1, 1), dt.date(2015, 1, 1)])]
    r = by_vaccine(run_case(kb, dt.date(1975, 6, 1), "ZH", h, contact_infants="no"))["dtp"]
    assert r.status == "up-to-date" and r.next_dose.date == dt.date(2035, 1, 1)
