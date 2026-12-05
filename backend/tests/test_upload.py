"""Phone upload sessions: token check, limits, hand-over and deletion (all in memory)."""
import time

from fastapi.testclient import TestClient

from navigator import upload
from navigator.api import app

client = TestClient(app)
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100


def _new():
    upload.reset_for_tests()
    s = client.post("/api/upload-sessions").json()
    return s, f"/api/upload-sessions/{s['id']}"


def test_create_returns_qr_and_url():
    s, _ = _new()
    assert s["upload_url"].endswith(f"/m/{s['id']}?t={s['token']}")
    assert "<svg" in s["qr_svg"] and s["expires_at"]


def test_phone_flow_and_delete():
    s, base = _new()
    t = s["token"]
    assert client.post(f"{base}/connect?t={t}").status_code == 200
    r = client.post(f"{base}/images?t={t}", files={"file": ("p.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 200 and r.json()["n"] == 0
    st = client.get(f"{base}?t={t}").json()
    assert st == {"connected": True, "count": 1, "done": False}
    img = client.get(f"{base}/images/0?t={t}")
    assert img.status_code == 200 and img.content == JPEG and img.headers["content-type"] == "image/jpeg"
    assert client.post(f"{base}/done?t={t}").status_code == 200
    assert client.delete(f"{base}?t={t}").status_code == 200
    assert client.get(f"{base}/images/0?t={t}").status_code == 410   # photos are gone
    assert s["id"] not in upload._sessions


def test_photo_is_dropped_once_fetched():
    """Read once: after the desktop fetched a photo, the server no longer holds its bytes."""
    s, base = _new()
    t = s["token"]
    other = JPEG + b"second"
    client.post(f"{base}/images?t={t}", files={"file": ("p.jpg", JPEG, "image/jpeg")})
    client.post(f"{base}/images?t={t}", files={"file": ("q.jpg", other, "image/jpeg")})
    assert client.get(f"{base}/images/0?t={t}").content == JPEG
    held = upload._sessions[s["id"]].images
    assert held[0] is None and held[1] == (other, "image/jpeg")       # only the unfetched one is left
    assert client.get(f"{base}/images/0?t={t}").status_code == 410     # a second read gets nothing
    assert client.get(f"{base}?t={t}").json()["count"] == 2            # numbering stays stable
    assert client.get(f"{base}/images/1?t={t}").content == other
    assert held == [None, None]


def test_sweep_expires_sessions_without_any_request(monkeypatch):
    """G1: an expired session is removed on a timer, even if nobody calls the API again."""
    monkeypatch.setattr(upload, "SWEEP_SECONDS", 0.05)
    with TestClient(app) as c:                       # runs the app lifespan, which starts the sweep
        s = c.post("/api/upload-sessions").json()
        c.post(f"/api/upload-sessions/{s['id']}/images?t={s['token']}",
               files={"file": ("p.jpg", JPEG, "image/jpeg")})
        upload._sessions[s["id"]].expires = time.time() - 1
        deadline = time.time() + 2
        while s["id"] in upload._sessions and time.time() < deadline:
            time.sleep(0.02)                         # no request to the server in this loop
        assert s["id"] not in upload._sessions


def test_shutdown_drops_all_sessions():
    with TestClient(app) as c:
        s = c.post("/api/upload-sessions").json()
        assert s["id"] in upload._sessions
    assert s["id"] not in upload._sessions


def test_wrong_token_and_type_and_limits():
    s, base = _new()
    t = s["token"]
    assert client.post(f"{base}/connect?t=wrong").status_code == 403
    assert client.post(f"{base}/images?t={t}", files={"file": ("p.gif", b"GIF89a", "image/gif")}).status_code == 415
    for _ in range(upload.MAX_IMAGES):
        assert client.post(f"{base}/images?t={t}", files={"file": ("p.jpg", JPEG, "image/jpeg")}).status_code == 200
    assert client.post(f"{base}/images?t={t}", files={"file": ("p.jpg", JPEG, "image/jpeg")}).status_code == 409


def test_expiry_drops_session():
    s, base = _new()
    upload._sessions[s["id"]].expires = time.time() - 1
    assert client.get(f"{base}?t={s['token']}").status_code == 410
    assert s["id"] not in upload._sessions


def test_phone_page_served():
    r = client.get("/m/some-id")
    assert r.status_code == 200 and "m.js" in r.text


def test_photo_size_limit_and_heic():
    s, base = _new()
    t = s["token"]
    big = b"\xff\xd8\xff" + b"0" * upload.MAX_BYTES
    assert client.post(f"{base}/images?t={t}", files={"file": ("p.jpg", big, "image/jpeg")}).status_code == 413
    assert client.get(f"{base}?t={t}").json()["count"] == 0
    r = client.post(f"{base}/images?t={t}", files={"file": ("p.heic", b"\x00\x00\x00\x18ftypheic", "image/heic")})
    assert r.status_code == 200


def test_event_stream_and_resume():
    """The laptop's event stream: hello first, then each phone event once, then expired when the session goes.
    With Last-Event-ID the stream resumes after the last event it saw."""
    s, base = _new()
    t = s["token"]
    client.post(f"{base}/connect?t={t}")
    client.post(f"{base}/images?t={t}", files={"file": ("p.jpg", JPEG, "image/jpeg")})
    client.post(f"{base}/done?t={t}")

    def events(headers=None):
        upload._sessions[s["id"]].expires = time.time() + 0.3     # ends the stream on its second pass
        body = client.get(f"{base}/events?t={t}", headers=headers or {}).text
        return [line.split(": ", 1)[1] for line in body.splitlines() if line.startswith("event: ")]

    assert events() == ["hello", "phone_connected", "image", "done", "expired"]
    s, base = _new()
    t = s["token"]
    client.post(f"{base}/connect?t={t}")
    client.post(f"{base}/images?t={t}", files={"file": ("p.jpg", JPEG, "image/jpeg")})
    client.post(f"{base}/done?t={t}")
    assert events({"last-event-id": "1"}) == ["hello", "done", "expired"]
    assert client.get(f"{base}/events?t=wrong").status_code in (403, 410)
