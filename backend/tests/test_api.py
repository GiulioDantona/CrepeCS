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
