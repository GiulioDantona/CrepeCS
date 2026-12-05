"""Every code the engine can emit renders in DE and FR; no brand names in results."""
import json
import re

import pytest

from navigator.booklet.demo import DEMO_IDS
from navigator.render.explainer import explainer
from navigator.render.text import Renderer

from .conftest import run_demo
from .test_invariants import random_case, run_case

ANSWERS = [{}, {"dt_basic_complete": "unknown", "risk_influenza": "yes", "risk_mening": "yes", "contact_infants": "yes",
                "covid_recent": "unknown", "risk_pneumo": "unknown"}]


def evaluations(kb):
    for cid in DEMO_IDS:
        for a in ANSWERS:
            yield run_demo(kb, cid, **a)
    import random
    rng = random.Random(7)
    for _ in range(60):
        dob, canton, history, facts = random_case(rng)
        yield run_case(kb, dob, canton, history, **facts)


@pytest.mark.parametrize("lang", ["de", "fr", "en", "it"])
def test_all_codes_render(kb, lang):
    rd = Renderer(kb, lang)
    own = kb.messages[lang]
    for ev in evaluations(kb):
        out = rd.evaluation(ev)
        for r in out["results"]:
            for key in ("status", "verdict", "permission", "insurance"):
                assert f"{key}.{r[key]}" in own
            for x in r["reasons"] + r["warnings"] + r["doctor_reasons"]:
                assert x["code"] in own, (lang, x["code"])
                assert "{" not in x["text"], x["text"]
            if r.get("calculation"):
                assert all("{" not in s for s in r["calculation"]["text"])
        for q in out["questions"]:
            assert not q["text"].startswith("q."), q["id"]
        ex = explainer(ev, rd)
        assert not re.search(r"\{\w+\}", json.dumps(ex, ensure_ascii=False))


def test_no_brand_names_in_results(kb):
    names = sorted({n for rec in kb.brands for n in rec["names"] if len(n) >= 5 and rec["vaccine"] not in ("unknown",)
                    and n[0].isupper() and not re.search(r"\s|-|\d", n) and not n.isupper()
                    and n.lower() not in GENERIC and not n.startswith("Men")}, key=len)
    for lang in ("de", "fr"):
        rd = Renderer(kb, lang)
        for cid in DEMO_IDS:
            ev = run_demo(kb, cid)
            text = json.dumps({"results": [{k: v for k, v in r.items() if k not in ("fired",)}
                                           for r in rd.evaluation(ev)["results"]],
                               "explainer": explainer(ev, rd)}, ensure_ascii=False)
            for n in names:
                assert n not in text, (cid, n)


GENERIC = {"influenza", "grippe", "covid", "tetanus", "zoster", "pneumokokken", "pneumocoques", "pneumococcal",
           "hepatitis", "tollwut", "typhus", "gelbfieber", "varizellen", "starrkrampf", "tetanol", "zecken",
           "zeckenimpfung", "tétanos", "fsme", "gürtelrose", "zona", "rage", "cholera"}


def test_explainer_four_sourced_rows(kb):
    """Only due, recommended vaccines; four rows each, every row with a source; DE and FR alike."""
    from navigator.render.explainer import CITES, ROWS, SHOWN_VERDICTS

    for vid, rows in CITES.items():
        assert set(rows) == set(ROWS)
        for ids in rows.values():
            assert ids and all(c in kb.citations for c in ids), (vid, ids)
    total = 0
    for cid in DEMO_IDS:
        ev = run_demo(kb, cid)
        shown = {r.vaccine for r in ev.results if r.verdict in SHOWN_VERDICTS and r.status not in ("up-to-date", "not-recommended")}
        per_lang = {}
        for lang in ("de", "fr", "en", "it"):
            ex = explainer(ev, Renderer(kb, lang))
            assert {i["vaccine"] for i in ex["items"]} == shown
            for item in ex["items"]:
                assert [r["key"] for r in item["rows"]] == list(ROWS)
                for row in item["rows"]:
                    assert row["text"] and row["sources"] and row["source_line"]
                    assert not row["text"].startswith("explainer."), row["text"]
                    assert row["text"].count(". ") <= 2, row["text"]   # 1 to 2 sentences (plus the case date)
            per_lang[lang] = [(i["vaccine"], len(i["rows"])) for i in ex["items"]]
            total += len(ex["items"])
        assert per_lang["de"] == per_lang["fr"]
    assert total > 0
