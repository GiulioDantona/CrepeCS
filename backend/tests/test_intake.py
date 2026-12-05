"""Paper questionnaire: only certain, valid readings are filled in; the rest is listed to check."""
import datetime as dt

from fastapi.testclient import TestClient

from navigator import api
from navigator.booklet.reader import ReaderUnavailable
from navigator.intake import SCHEMA, RawIntake, normalise_intake

REF = dt.date(2026, 12, 5)
CANTONS = {"ZH", "BE", "TI", "GE", "VD"}
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100


def raw(**kw) -> RawIntake:
    base = {
        "form_language": "fr",
        "dob_text": "14.03.1992", "dob_certain": True,
        "explainer_language": {"value": "fr", "certain": True},
        "booklet": {"value": "home", "certain": True},
        "requested": [{"vaccine": "tbe", "certain": True}, {"vaccine": "influenza", "certain": False}],
        "check_all": {"value": "blank", "certain": True},
        "other_text": "",
        "health": {f: {"value": "no", "certain": True} for f in
                   ("pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure", "fever")},
        "canton_text": "zh", "canton_certain": True,
    }
    base.update(kw)
    return RawIntake.model_validate(base)


def test_certain_values_are_filled():
    out = normalise_intake(raw(), REF, CANTONS)
    f = out["fill"]
    assert f["dob"] == "1992-03-14" and f["canton"] == "ZH" and f["explainer_lang"] == "fr"
    assert f["booklet"] == "home" and f["requested"] == ["tbe"]
    assert f["facts"]["fever"] == "no" and len(f["facts"]) == 6
    assert {"field": "requested.influenza", "as_read": ""} in out["check"]
    assert out["form_language"] == "fr"


def test_uncertain_or_invalid_values_are_never_filled():
    health = {f: {"value": "no", "certain": True} for f in
              ("pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure")}
    health["fever"] = {"value": "yes", "certain": False}
    out = normalise_intake(raw(dob_text="14.03.19?2", dob_certain=False, canton_text="Zürich", health=health,
                               explainer_language={"value": "it", "certain": False}), REF, CANTONS)
    f = out["fill"]
    assert "dob" not in f and "canton" not in f and "explainer_lang" not in f and "fever" not in f["facts"]
    fields = {c["field"]: c["as_read"] for c in out["check"]}
    assert fields["dob"] == "14.03.19?2" and fields["canton"] == "Zürich"
    assert fields["facts.fever"] == "yes" and fields["explainer_lang"] == "it"


def test_certain_but_impossible_date_is_not_filled():
    out = normalise_intake(raw(dob_text="31.02.1992"), REF, CANTONS)
    assert "dob" not in out["fill"] and out["check"][0]["field"] == "dob"
    out = normalise_intake(raw(dob_text="01.01.2030"), REF, CANTONS)
    assert "dob" not in out["fill"]


def test_blank_fields_are_listed():
    health = {f: {"value": "blank", "certain": True} for f in
              ("pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure", "fever")}
    out = normalise_intake(raw(dob_text="", health=health, booklet={"value": "blank", "certain": True},
                               canton_text=""), REF, CANTONS)
    assert "dob" in out["blank"] and "booklet" in out["blank"] and "facts.fever" in out["blank"]
    assert out["fill"]["facts"] == {} and "canton" not in out["fill"]


def test_schema_has_no_name_field():
    assert not any("name" in k for k in SCHEMA["properties"])


def test_read_intake_endpoint(monkeypatch):
    monkeypatch.setattr(api, "read_intake", lambda *a, **k: raw())
    client = TestClient(api.app)
    r = client.post("/api/read-intake", files={"image": ("s.jpg", JPEG, "image/jpeg")}, data={"reference_date": "2026-12-05"})
    assert r.status_code == 200 and r.json()["fill"]["canton"] == "ZH"

    def fail(*a, **k):
        raise ReaderUnavailable("no key")
    monkeypatch.setattr(api, "read_intake", fail)
    r = client.post("/api/read-intake", files={"image": ("s.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 503 and r.json()["error"] == "reader-unavailable"


def test_intake_qr_has_four_languages():
    r = TestClient(api.app).get("/api/intake-qr").json()
    assert [c["lang"] for c in r["codes"]] == ["de", "fr", "it", "en"]
    assert r["codes"][1]["url"].endswith("/intake-form.html?lang=fr")
    assert r["codes"][1]["label"] == "Questionnaire en français"
    assert r["local_only"] is False   # the test client's host is "testserver"
