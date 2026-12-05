from fastapi.testclient import TestClient

from navigator.api import app

client = TestClient(app)


def test_meta():
    r = client.get("/api/meta?lang=fr")
    assert r.status_code == 200
    body = r.json()
    assert body["lang"] == "fr" and len(body["cantons"]) == 26 and body["messages"]["tri.unknown"] == "Je ne sais pas"


def test_demo_evaluate_explainer():
    demo = client.get("/api/demo/B2?reference_date=2026-12-05").json()
    case = {"dob": demo["dob"], "canton": demo["canton"], "reference_date": "2026-12-05", "history": demo["doses"],
            "facts": {f: "no" for f in ("pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure", "fever")}}
    ev = client.post("/api/evaluate", json={"case": case, "lang": "de"}).json()
    assert ev["age"] == 67 and ev["results"] and ev["questions"]
    assert ev["server_ms"] < 2000
    zoster = next(r for r in ev["results"] if r["vaccine"] == "zoster")
    assert zoster["text"]["next_dose"] == "Ab 15.12.2026"
    ex = client.post("/api/explainer", json={"case": case, "lang": "it"}).json()
    assert ex["lang"] == "it" and "items" in ex and ex["reminders"]


def test_read_booklet_without_key(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(k, raising=False)
    from navigator.booklet import reader
    monkeypatch.setattr(reader, "read_page", lambda *a, **k: (_ for _ in ()).throw(reader.ReaderUnavailable("no key")))
    import navigator.api as api
    monkeypatch.setattr(api, "read_page", reader.read_page)
    r = client.post("/api/read-booklet", files={"image": ("p.jpg", b"\xff\xd8\xff", "image/jpeg")}, data={"dob": "1990-01-01"})
    assert r.status_code == 503 and r.json()["error"] == "reader-unavailable"


def test_frontend_served():
    assert client.get("/").status_code == 200
    assert client.get("/app.js").status_code == 200


# ------------------------------------------------------------------ errors, languages, privacy

FIRST_NO = {f: "no" for f in ("pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure", "fever")}


def demo_case(cid):
    demo = client.get(f"/api/demo/{cid}?reference_date=2026-12-05").json()
    return {"dob": demo["dob"], "canton": demo["canton"], "reference_date": "2026-12-05", "history": demo["doses"],
            "facts": FIRST_NO}


def test_health_and_demo_cases():
    assert client.get("/api/health").json() == {"ok": True}
    for cid in ("B1", "B2", "B3", "B4", "B5"):
        d = client.get(f"/api/demo/{cid}?reference_date=2026-12-05").json()
        assert d["doses"] and d["pages"] and all(p["image"].startswith("/booklets/") for p in d["pages"])
    assert client.get("/api/demo/B9").status_code == 404


def test_invalid_case_is_rejected():
    case = {**demo_case("B1"), "canton": "XX"}
    assert client.post("/api/evaluate", json={"case": case, "lang": "de"}).status_code == 422
    case = {**demo_case("B1"), "facts": {"fever": "maybe"}}
    assert client.post("/api/evaluate", json={"case": case, "lang": "de"}).status_code == 422


def test_unknown_language_falls_back_to_english():
    assert client.get("/api/meta?lang=es").json()["lang"] == "en"


def test_same_decision_in_every_language():
    """Requirements 4.7: only the wording changes with the language, never the decision."""
    keys = ("vaccine", "status", "verdict", "permission", "insurance", "next_dose")
    for cid in ("B1", "B2", "B3", "B4", "B5"):
        out = {}
        for lang in ("de", "fr", "en", "it"):
            ev = client.post("/api/evaluate", json={"case": demo_case(cid), "lang": lang}).json()
            out[lang] = ([{k: r[k] for k in keys} for r in ev["results"]], [q["id"] for q in ev["questions"]])
        assert out["de"] == out["fr"] == out["en"] == out["it"], cid


def test_responses_are_not_cached():
    for r in (client.get("/api/health"), client.get("/"), client.get("/api/meta"),
              client.post("/api/evaluate", json={"case": demo_case("B1"), "lang": "de"})):
        assert r.headers["cache-control"] == "no-store"


def test_access_log_holds_no_personal_data(caplog):
    """Requirements 4.10: method, path, status and duration only; no body, no query string."""
    import logging
    caplog.set_level(logging.INFO, logger="navigator")
    case = demo_case("B2")
    client.post("/api/evaluate", json={"case": case, "lang": "fr"})
    client.get("/api/upload-sessions/abc?t=SECRET-TOKEN-123")
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "/api/evaluate" in text
    for leak in (case["dob"], "SECRET-TOKEN-123", "NE"):
        assert leak not in text, leak


def test_oversized_booklet_photo_is_refused(monkeypatch):
    import navigator.api as api
    monkeypatch.setattr(api, "read_page", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not be read")))
    big = b"\xff\xd8\xff" + b"0" * (api.MAX_IMAGE + 1)
    r = client.post("/api/read-booklet", files={"image": ("p.jpg", big, "image/jpeg")}, data={"dob": "1990-01-01"})
    assert r.status_code == 413


def test_handout_pdf_needs_playwright():
    import importlib.util

    import pytest
    if importlib.util.find_spec("playwright") is not None:
        pytest.skip("Playwright installed: the PDF path is exercised by hand")
    r = client.post("/api/handout.pdf", json={"case": demo_case("B1"), "lang": "de"})
    assert r.status_code == 501 and r.json()["error"] == "playwright-not-installed"
