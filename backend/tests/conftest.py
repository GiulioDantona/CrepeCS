import datetime as dt

import pytest

from navigator.booklet.demo import demo_history
from navigator.engine.models import Case, Dose, ExactDate, PartialDate
from navigator.engine.pipeline import evaluate
from navigator.knowledge.loader import load_bundle

REF = dt.date(2026, 12, 5)
FIRST_NO = {f: "no" for f in ("pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure", "fever")}


@pytest.fixture(scope="session")
def kb():
    return load_bundle()


def by_vaccine(ev):
    return {r.vaccine: r for r in ev.results}


def run_demo(kb, cid, **facts):
    meta, history = demo_history(cid, REF, kb)
    case = Case(dob=meta["dob"], canton=meta["canton"], reference_date=REF, history=history,
                facts={**FIRST_NO, **facts})
    return evaluate(case, kb)


def dose(i, vaccine, day, antigens=None, **kw):
    date = ExactDate(date=day) if isinstance(day, dt.date) else PartialDate(year=day)
    return Dose(id=f"d{i}", vaccine=vaccine, antigens=antigens or ([vaccine] if vaccine != "dtp" else ["d", "T"]),
                date=date, **kw)


def run_case(kb, dob, canton, history, ref=REF, requested=(), **facts):
    case = Case(dob=dob, canton=canton, reference_date=ref, history=history,
                facts={**FIRST_NO, **facts}, requested=list(requested))
    return evaluate(case, kb)
