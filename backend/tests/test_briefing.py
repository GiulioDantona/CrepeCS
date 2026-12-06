"""Pharmacist briefing (render/briefing.py, pdf-design/templates/briefing.html.j2)."""
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from navigator.api import app
from navigator.booklet.demo import DEMO_IDS, demo_history
from navigator.engine.models import Case, CandidateDates
from navigator.engine.pipeline import evaluate
from navigator.render import pdfdesign
from navigator.render.briefing import FIRST, briefing
from navigator.render.text import LANGS, Renderer

from .conftest import FIRST_NO, REF
from .test_handout import foreign_fragments, visible_text

TEMPLATE = Path(pdfdesign.PDF_DESIGN) / "templates" / "briefing.html.j2"
LABELS = Path(pdfdesign.PDF_DESIGN) / "labels"
B2_ANSWERS = dict(risk_rsv_high="no", risk_mening="no", covid_recent="no", contact_infants="no",
                  mening_exposure="no", dt_basic_complete="yes")


def demo_case(kb, cid="B2", **facts):
    meta, history = demo_history(cid, REF, kb)
    return Case(dob=meta["dob"], canton=meta["canton"], reference_date=REF, history=history,
                facts={**FIRST_NO, **B2_ANSWERS, **facts})


def brief(kb, case, lang="en", **kw):
    return briefing(evaluate(case, kb), Renderer(kb, lang), case, **kw)


def test_b2_decisions_in_action_order(kb):
    data = brief(kb, demo_case(kb))
    rows = [(d["verdict"], d["vaccine"]) for d in data["decisions"]]
    assert rows[:5] == [("give-here", "Flu"), ("give-here", "Covid-19"), ("give-here", "Tick-borne encephalitis"),
                        ("give-here", "Diphtheria, tetanus"), ("doctor", "Pneumococci")]
    tbe = data["decisions"][2]
    assert (tbe["dose"]["dose"], tbe["dose"]["of"]) == (1, 3) and tbe["insurance"] == "Covered"
    assert "NE" in data["decisions"][4]["why"]                    # why the doctor: canton list
    later = [d for d in data["decisions"] if not d["act"]]
    assert all(not d["insurance"] for d in later)
    assert next(d for d in later if d["verdict"] == "not-yet")["next"]   # shingles dose 2: a date


def test_check_first_lists_what_needs_the_pharmacist(kb):
    case = demo_case(kb, pregnant="yes", fever="unknown")
    data = brief(kb, case, confirmed=[case.history[0].id])
    texts = [c["text"] for c in data["check"]]
    assert "Pregnant: Yes" in texts and "Fever, acute illness: I don't know" in texts
    assert [c["kind"] for c in data["check"]].count("confirmed") == 1
    assert brief(kb, demo_case(kb))["check"] == []                 # all no, nothing unsure: nothing to check


def test_unsure_entry_is_flagged_twice(kb):
    case = demo_case(kb)
    d = case.history[-1]
    unsure = d.model_copy(update={"date": CandidateDates(dates=[d.date.date, d.date.date.replace(day=1)]),
                                  "flags": ["digits-ambiguous"]})
    case = case.model_copy(update={"history": case.history[:-1] + [unsure]})
    data = brief(kb, case)
    assert any(c["kind"] == "entry" and "Digits can be read more than one way" in c["text"] for c in data["check"])
    row = next(r for r in data["record"] if r["state"] == "uncertain")
    assert " / " in row["date"] and "Digits" in row["note"]


def test_all_answers_safety_first(kb):
    case = demo_case(kb)
    answers = brief(kb, case)["answers"]
    assert [a["first"] for a in answers][:len(FIRST)] == [True] * len(FIRST)
    assert len(answers) == len(case.facts) and not any(a["first"] for a in answers[len(FIRST):])


def test_answers_show_every_choice_and_the_chosen_one(kb):
    a = next(x for x in brief(kb, demo_case(kb, fever="unknown"))["answers"] if x["question"] == "Fever, acute illness")
    assert [(o["text"], o["chosen"]) for o in a["options"]] == [("Yes", False), ("No", False), ("I don't know", True)]
    html = pdfdesign.render_briefing(brief(kb, demo_case(kb, fever="unknown")), "")
    assert "Fever, acute illness?" in html and '<span class="choice is-chosen flag">I don&#39;t know</span>' in html


def test_one_open_reason_lists_every_vaccine_it_holds(kb):
    check = brief(kb, demo_case(kb, fever="unknown"))["check"]
    open_ = [c["text"] for c in check if c["kind"] == "open"]
    assert len(open_) == len(set(t.split(": ", 1)[1] for t in open_))   # each reason once
    assert any(t.startswith("Flu, Covid-19") for t in open_)


def test_handover_note_is_printed_as_written(kb):
    case = demo_case(kb)
    html = pdfdesign.render_briefing(brief(kb, case, note="  Asked about travel to Kenya.\n<b>Nervous</b> about needles.  "), "")
    assert "Handover note" in html and "Asked about travel to Kenya.\n&lt;b&gt;Nervous&lt;/b&gt; about needles.</p>" in html
    assert "Handover note" not in pdfdesign.render_briefing(brief(kb, case), "")      # no note, no box


def test_no_booklet(kb):
    case = Case(dob="1960-01-01", canton="ZH", reference_date=REF, history="no-booklet", facts=FIRST_NO)
    data = brief(kb, case)
    assert data["record"] == [] and data["person"]["no_booklet"]


# ---------------------------------------------------------------- template and language

def test_template_has_no_words():
    src = TEMPLATE.read_text(encoding="utf-8")
    src = re.sub(r"\{#.*?#\}|\{%.*?%\}|\{\{.*?\}\}", " ", src, flags=re.S)
    words = re.findall(r"[A-Za-zÀ-ÿ]{2,}", visible_text(src))
    assert not words, f"literal text in the template: {words[:10]}"


def test_template_words_exist():
    keys = set(pdfdesign.module().load_labels("de"))
    used = set(re.findall(r'\bt\("([\w.]+\w)"', TEMPLATE.read_text(encoding="utf-8")))   # brief.state.~: below
    used |= {f"brief.state.{s}" for s in ("uncertain", "confirmed", "manual")}
    assert used <= keys, used - keys


@pytest.mark.parametrize("lang", LANGS)
def test_briefing_is_one_language(kb, lang):
    labels = json.loads((LABELS / f"{lang}.json").read_text(encoding="utf-8"))
    foreign = foreign_fragments(kb, lang)
    for cid in DEMO_IDS:
        case = demo_case(kb, cid)
        html = pdfdesign.render_briefing(brief(kb, case, lang, confirmed=[case.history[0].id]), "")
        text = visible_text(html)
        assert f'<html lang="{lang}">' in html and labels["brief.section.check"] in text
        mixed = sorted(f for f in foreign if f in text)
        assert not mixed, (cid, lang, mixed[:5])
        entries = re.findall(r'<td class="e" translate="no">', html)      # booklet text as written
        assert len(entries) == len(case.history), cid


def test_api(kb):
    case = demo_case(kb)
    body = {"case": json.loads(case.model_dump_json()), "lang": "de", "pharmacy": {"name": "Apotheke Test"},
            "confirmed": [case.history[0].id], "note": "Kundin fragt nach Reiseimpfungen."}
    r = TestClient(app).post("/api/briefing", json=body)
    assert r.status_code == 200 and "Apotheke Test" in r.text and "Zuerst prüfen" in r.text
    assert "Notiz zur Übergabe" in r.text and "Kundin fragt nach Reiseimpfungen." in r.text
    assert TestClient(app).post("/api/briefing", json={**body, "note": "x" * 2001}).status_code == 422
    assert 'src="http://testserver/brand/logo-pointvaccin.png"' in r.text     # the app's logo, absolute
