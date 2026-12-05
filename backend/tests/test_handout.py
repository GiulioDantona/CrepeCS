"""A4 handout (pdf-design/ template): B1 on 05.12.2026 has the structure of the Meier reference."""
import datetime as dt
import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from navigator.api import app
from navigator.booklet.demo import demo_history
from navigator.engine.models import FIRST_FORM_FACTS, Case
from navigator.engine.pipeline import evaluate
from navigator.knowledge.loader import load_bundle
from navigator.render import pdfdesign
from navigator.render.handout import handout
from navigator.render.text import Renderer

REF = dt.date(2026, 12, 5)
SAMPLE = Path(__file__).resolve().parents[2] / "pdf-design" / "data" / "sample_meier.json"
QA_FULL = ["Warum für Sie?", "Wie läuft es ab?", "Was kann passieren?", "Wann besser nicht?", "Was kostet es?"]


def b1_case() -> Case:
    """Booklet B1 as in the reference: not pregnant, no chronic disease, no risk at work."""
    kb = load_bundle()
    demo, doses = demo_history("B1", REF, kb)
    facts = {f: "no" for f in FIRST_FORM_FACTS}
    case = Case(dob=demo["dob"], canton=demo["canton"], reference_date=REF, history=doses, facts=facts)
    for q in evaluate(case, kb).questions:
        if q.kind == "tri":
            facts[q.id] = "no"
    return Case(dob=demo["dob"], canton=demo["canton"], reference_date=REF, history=doses, facts=facts)


def b1_html(lang="de"):
    kb = load_bundle()
    case = b1_case()
    data = handout(evaluate(case, kb), Renderer(kb, lang), case)
    return data, *pdfdesign.render(data, "/handout-fonts")


def structure(html: str) -> list[list[str]]:
    """Per page: the section labels in order (overview, timeline, record) and the closing headings."""
    pages = html.split('<section class="page">')[1:]
    out = []
    for p in pages:
        labels = re.findall(r'<div class="row section">\s*<div class="label">([^<]+)', p)
        labels += re.findall(r"<h3>([^<]+)</h3>", p)
        out.append([x.strip() for x in labels])
    return out


def test_b1_matches_reference_structure():
    data, html, pages = b1_html()
    ref_html, ref_pages = pdfdesign.render(json.loads(SAMPLE.read_text(encoding="utf-8")), "/handout-fonts")
    assert pages == ref_pages == 3
    assert html.count('<section class="page">') == 3
    assert structure(html) == structure(ref_html)
    assert structure(html)[0] == ["Das Wichtigste", "Alle Impfungen"]
    assert structure(html)[2] == ["Was als Nächstes kommt", "Was wir in Ihrem Impfausweis gelesen haben",
                                  "Grundlagen", "Beraten durch"]


def test_b1_content():
    data, html, _ = b1_html()
    status = {i["name"]: i["status"] for i in data["items"]}
    assert status["FSME"] == "due" and status["Diphtherie, Starrkrampf"] == "current"
    assert len(data["items"]) == 8
    tbe = next(d for d in data["details"] if d["id"] == "tbe")
    assert tbe["size"] == "full" and [q["q"] for q in tbe["qa"]] == QA_FULL
    assert all(q["cite"] for q in tbe["qa"])                 # every answer rests on a source
    kb = load_bundle()
    assert all(c in kb.citations for q in tbe["qa"] for c in q["cite"])
    assert "Mehr auf Seite 2" in html
    # The TBE entry read as 19.01. or 19.11.2016 is flagged, and does not change the result.
    unc = [r for r in data["record"] if r.get("uncertain")]
    assert len(unc) == 1 and "19.11.2016" in unc[0]["note"]
    assert len(data["record"]) == 16
    assert any("Impfplan" in s for s in data["sources"]) and any("zh.ch" in s for s in data["sources"])


def test_french_texts_and_api():
    data, _, _ = b1_html("fr")
    assert data["summary_sentences"][0].startswith("Encéphalite à tiques")
    assert data["status_labels"]["due"] == "À faire maintenant"
    client = TestClient(app)
    body = {"case": json.loads(b1_case().model_dump_json()), "lang": "de", "pharmacy": {"name": "Apotheke Test"}}
    r = client.post("/api/handout", json=body)
    assert r.status_code == 200 and r.headers["x-handout-pages"] == "3"
    assert "Apotheke Test" in r.text and "/handout-fonts/SourceSans3.ttf" in r.text
    assert client.get("/handout-fonts/SourceSans3.ttf").status_code == 200
