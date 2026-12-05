"""A4 handout (pdf-design/ template): B1 on 05.12.2026 has the structure of the Meier reference."""
import datetime as dt
import json
import re
from html import unescape
from pathlib import Path

import pytest

from fastapi.testclient import TestClient

from navigator.api import app
from navigator.booklet.demo import DEMO_IDS, demo_history
from navigator.engine.models import FIRST_FORM_FACTS, Case
from navigator.engine.pipeline import evaluate
from navigator.knowledge.loader import load_bundle
from navigator.render import pdfdesign
from navigator.render.handout import handout
from navigator.render.text import LANGS, Renderer

REF = dt.date(2026, 12, 5)
SAMPLE = Path(__file__).resolve().parents[2] / "pdf-design" / "data" / "sample_meier.json"
QA_FULL = ["Warum für Sie?", "Wie läuft es ab?", "Was kann passieren?", "Wann besser nicht?", "Was kostet es?"]


def b1_case(cid: str = "B1") -> Case:
    """Booklet B1 as in the reference: not pregnant, no chronic disease, no risk at work."""
    kb = load_bundle()
    demo, doses = demo_history(cid, REF, kb)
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
    data, html, _ = b1_html("fr")
    text = visible_text(html)
    assert '<html lang="fr">' in html
    assert "Encéphalite à tiques" in text and "À faire maintenant" in text and "L'essentiel" in text
    assert "Das Wichtigste" not in text and "Seite" not in text
    client = TestClient(app)
    body = {"case": json.loads(b1_case().model_dump_json()), "lang": "de", "pharmacy": {"name": "Apotheke Test"}}
    r = client.post("/api/handout", json=body)
    assert r.status_code == 200 and r.headers["x-handout-pages"] == "3"
    assert "Apotheke Test" in r.text and "/handout-fonts/SourceSans3.ttf" in r.text
    assert client.get("/handout-fonts/SourceSans3.ttf").status_code == 200


# ---------------------------------------------------------------- one language per handout
# The handout has two text sources: the case (catalog texts, rendered by handout.py with one
# Renderer) and the template's own words (pdf-design/labels/<lang>.json). These tests pin
# the structure, so a page can never mix languages again.

TEMPLATE = Path(pdfdesign.PDF_DESIGN) / "templates" / "impfstatus.html.j2"
LABELS = Path(pdfdesign.PDF_DESIGN) / "labels"


def visible_text(html: str) -> str:
    """The words a reader sees: no CSS, no SVG, no tags, entities decoded."""
    html = re.sub(r"<(style|svg)\b.*?</\1>", " ", html, flags=re.S)
    return unescape(re.sub(r"<[^>]+>", " ", html))


def test_template_has_no_words():
    """Every word on the page comes from the case or labels/<lang>.json, never from the markup."""
    src = TEMPLATE.read_text(encoding="utf-8")
    src = re.sub(r"\{#.*?#\}|\{%.*?%\}|\{\{.*?\}\}", " ", src, flags=re.S)
    words = re.findall(r"[A-Za-zÀ-ÿ]{2,}", visible_text(src))
    assert not words, f"literal text in the template: {words[:10]}"


def test_label_files_complete():
    mod = pdfdesign.module()
    assert set(mod.LANGS) == set(LANGS)
    keys = {lang: set(mod.load_labels(lang)) for lang in mod.LANGS}
    assert all(k == keys["de"] for k in keys.values()), {l: k ^ keys["de"] for l, k in keys.items()}
    assert {f"status.{s}" for s in mod.STATUS_ORDER} <= keys["de"]
    used = set(re.findall(r'\bt\("([\w.]+)"', TEMPLATE.read_text(encoding="utf-8")))
    assert used <= keys["de"], used - keys["de"]


def test_language_is_required():
    mod = pdfdesign.module()
    sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        mod.build_context({**sample, "document": {**sample["document"], "lang": "es"}})
    with pytest.raises(KeyError):
        mod.build_context({**sample, "document": {k: v for k, v in sample["document"].items() if k != "lang"}})


def foreign_fragments(kb, lang: str) -> set[str]:
    """Sentence pieces that exist in another language's catalog or labels but not in this one."""
    def fragments(texts):
        out = set()
        for t in texts:
            for part in re.split(r"\{\w+\}", t):
                part = part.strip(" ,.:;()")
                if len(part) >= 12 and " " in part:
                    out.add(part)
        return out

    def texts(lg):
        return list(kb.messages[lg].values()) + list(json.loads((LABELS / f"{lg}.json").read_text(encoding="utf-8")).values())

    own = "\n".join(texts(lang))
    other = set().union(*(fragments(texts(lg)) for lg in LANGS if lg != lang))
    return {f for f in other if f not in own}


@pytest.mark.parametrize("lang", LANGS)
def test_handout_is_one_language(lang):
    kb = load_bundle()
    labels = json.loads((LABELS / f"{lang}.json").read_text(encoding="utf-8"))
    foreign = foreign_fragments(kb, lang)
    for cid in DEMO_IDS:
        case = b1_case(cid)
        data = handout(evaluate(case, kb), Renderer(kb, lang), case)
        html, _ = pdfdesign.render(data, "/handout-fonts")
        text = visible_text(html)
        assert f'<html lang="{lang}">' in html
        assert labels["section.summary"] in text and labels["closing.sources"] in text, cid
        mixed = sorted(f for f in foreign if f in text)
        assert not mixed, (cid, lang, mixed[:5])


@pytest.mark.parametrize("lang", LANGS)
def test_official_texts_are_never_translated(lang):
    """Official document titles and booklet entries stay word for word in every handout language,
    and are marked translate="no" so browser page translation leaves them alone too."""
    kb = load_bundle()
    case = b1_case()
    data = handout(evaluate(case, kb), Renderer(kb, lang), case)
    html, _ = pdfdesign.render(data, "/handout-fonts")
    sources = re.search(r'<ol translate="no">(.*?)</ol>', html, re.S)
    assert sources, "source list must carry translate=no"
    listed = unescape(sources.group(1))
    for title in ("Schweizerischer Impfplan 2026", "Referenzdokument Prophylaktische Impfungen (KLV Art. 12a)"):
        assert title == kb.sources[{"Schweizerischer Impfplan 2026": "D01"}.get(title, "D02")]["title"]
        assert title in listed, (lang, title)
    entries = [unescape(e) for e in re.findall(r'<td class="en" translate="no">([^<]*)</td>', html)]
    assert sorted(entries) == sorted(r["entry"] for r in data["record"]) and "FSME-Immun 0,5 ml" in entries
