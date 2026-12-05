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
        "requested": [{"vaccine": "tbe", "certain": True}, {"vaccine": "influenza", "certain": False}],
        "check_all": {"value": "blank", "certain": True},
        "other_text": "",
        "health": {f: {"value": "no", "certain": True} for f in
                   ("pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure", "fever")},
        "canton_text": "ti", "canton_certain": True,
        "additional_text": "Allergie gegen Penicillin",
    }
    base.update(kw)
    return RawIntake.model_validate(base)


def test_certain_values_are_filled():
    out = normalise_intake(raw(), REF, CANTONS)
    f = out["fill"]
    assert f["dob"] == "1992-03-14" and f["explainer_lang"] == "fr"   # the sheet's language
    assert f["requested"] == ["tbe"] and f["additional_text"] == "Allergie gegen Penicillin"
    # The canton the person lives in is a note, never the visit's (pharmacy's) canton.
    assert f["residence_canton"] == "TI" and "canton" not in f
    assert f["facts"]["fever"] == "no" and len(f["facts"]) == 6
    assert {"field": "requested.influenza", "as_read": ""} in out["check"]
    assert out["form_language"] == "fr"


def test_uncertain_or_invalid_values_are_never_filled():
    health = {f: {"value": "no", "certain": True} for f in
              ("pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure")}
    health["fever"] = {"value": "yes", "certain": False}
    out = normalise_intake(raw(dob_text="14.03.19?2", dob_certain=False, canton_text="Zürich", health=health,
                               form_language="unknown"), REF, CANTONS)
    f = out["fill"]
    assert "dob" not in f and "residence_canton" not in f and "explainer_lang" not in f and "fever" not in f["facts"]
    fields = {c["field"]: c["as_read"] for c in out["check"]}
    assert fields["dob"] == "14.03.19?2" and fields["residence_canton"] == "Zürich"
    assert fields["facts.fever"] == "yes"


def test_certain_but_impossible_date_is_not_filled():
    out = normalise_intake(raw(dob_text="31.02.1992"), REF, CANTONS)
    assert "dob" not in out["fill"] and out["check"][0]["field"] == "dob"
    out = normalise_intake(raw(dob_text="01.01.2030"), REF, CANTONS)
    assert "dob" not in out["fill"]


def test_blank_fields_are_listed():
    health = {f: {"value": "blank", "certain": True} for f in
              ("pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure", "fever")}
    out = normalise_intake(raw(dob_text="", health=health, canton_text="", additional_text=""), REF, CANTONS)
    assert "dob" in out["blank"] and "residence_canton" in out["blank"] and "facts.fever" in out["blank"]
    assert out["fill"]["facts"] == {} and "residence_canton" not in out["fill"] and "additional_text" not in out["fill"]


def test_schema_follows_the_new_sheet():
    props = SCHEMA["properties"]
    assert not any("name" in k for k in props)
    assert "booklet" not in props and "explainer_language" not in props and "additional_text" in props


def test_read_intake_endpoint(monkeypatch):
    monkeypatch.setattr(api, "read_intake", lambda *a, **k: raw())
    client = TestClient(api.app)
    r = client.post("/api/read-intake", files={"image": ("s.jpg", JPEG, "image/jpeg")}, data={"reference_date": "2026-12-05"})
    assert r.status_code == 200 and r.json()["fill"]["residence_canton"] == "TI"

    def fail(*a, **k):
        raise ReaderUnavailable("no key")
    monkeypatch.setattr(api, "read_intake", fail)
    r = client.post("/api/read-intake", files={"image": ("s.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 503 and r.json()["error"] == "reader-unavailable"


def test_intake_qr_is_one_code_to_the_language_choice():
    r = TestClient(api.app).get("/api/intake-qr").json()
    assert r["url"].endswith("/intake-form.html") and "<svg" in r["svg"]
    assert r["local_only"] is False   # the test client's host is "testserver"
