"""Phone upload sessions for the QR code flow (in memory only).

The desktop creates a session and shows its QR code; the phone opens /m/{id}?t=...,
sends one photo per request, and the desktop fetches each photo and hands it to the
same reading path as the file input. Photos live in this process's memory only:
never on disk and never in a log.

How long a photo stays on the server:
- Read once: the server drops a photo as soon as the desktop has fetched it.
- A session (and any photo not fetched yet) ends when the desktop deletes it or
  15 minutes after it was created, whichever comes first.
- A background sweep removes expired sessions every 30 seconds, also when no request
  comes in (desktop crashed or offline), so nothing outlives 15 minutes by more than that.

Sessions are a dict in this process, so the app must run with ONE uvicorn worker.
"""
from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import json
import os
import secrets
import threading
import time
import uuid
from dataclasses import dataclass, field

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse

from .render.pdfdesign import qr_svg

TTL_SECONDS = 15 * 60
SWEEP_SECONDS = 30
MAX_IMAGES = 12
MAX_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/heic", "image/heif"}

router = APIRouter(prefix="/api/upload-sessions")


@dataclass
class Session:
    id: str
    token: str
    expires: float
    connected: bool = False
    done: bool = False
    images: list[tuple[bytes, str] | None] = field(default_factory=list)   # None: fetched, gone
    events: list[dict] = field(default_factory=list)   # {"type": ..., "n": ...}; index = event id


_sessions: dict[str, Session] = {}
_lock = threading.Lock()


def _cleanup() -> None:
    """Drop expired sessions (and their photos). Runs on every request."""
    now = time.time()
    with _lock:
        for sid in [k for k, s in _sessions.items() if s.expires <= now]:
            del _sessions[sid]


async def _sweep_forever() -> None:
    """Expire sessions on a clock, not only when a request happens to arrive."""
    while True:
        await asyncio.sleep(SWEEP_SECONDS)
        _cleanup()


@contextlib.asynccontextmanager
async def lifespan(app):
    """Runs the sweep while the server is up; on shutdown every session is dropped."""
    task = asyncio.create_task(_sweep_forever())
    try:
        yield
    finally:
        task.cancel()
        with _lock:
            _sessions.clear()


def _session(sid: str, t: str) -> Session:
    _cleanup()
    with _lock:
        s = _sessions.get(sid)
    if s is None:
        raise HTTPException(410, "session expired")
    if not t or not secrets.compare_digest(t, s.token):
        raise HTTPException(403, "invalid link")
    return s


def _emit(s: Session, kind: str, **data) -> None:
    with _lock:
        s.events.append({"type": kind, **data})


def _base_url(request: Request) -> str:
    base = os.environ.get("PUBLIC_BASE_URL", "").strip()
    return (base or str(request.base_url)).rstrip("/")


@router.post("")
def create_session(request: Request):
    _cleanup()
    s = Session(id=str(uuid.uuid4()), token=secrets.token_urlsafe(32), expires=time.time() + TTL_SECONDS)
    with _lock:
        _sessions[s.id] = s
    url = f"{_base_url(request)}/m/{s.id}?t={s.token}"
    return {
        "id": s.id,
        "token": s.token,
        "upload_url": url,
        "qr_svg": qr_svg(url),
        "expires_at": dt.datetime.fromtimestamp(s.expires, dt.timezone.utc).isoformat(),
    }


@router.get("/{sid}")
def session_status(sid: str, t: str = ""):
    """Polling fallback for browsers or proxies where Server-Sent Events do not get through."""
    s = _session(sid, t)
    return {"connected": s.connected, "count": len(s.images), "done": s.done}


@router.get("/{sid}/events")
async def session_events(sid: str, request: Request, t: str = ""):
    """Server-Sent Events for the desktop: phone_connected, image (n), done, expired."""
    s = _session(sid, t)
    try:
        start = int(request.headers.get("last-event-id", "-1")) + 1
    except ValueError:
        start = 0

    async def stream():
        sent = start
        idle = 0.0
        yield "retry: 2000\n\n"
        # Tells the desktop that events get through. Some proxies (e.g. a Cloudflare quick
        # tunnel) hold the stream back; without this event the desktop falls back to polling.
        yield "event: hello\ndata: {}\n\n"
        while True:
            if await request.is_disconnected():
                return
            _cleanup()
            with _lock:
                alive = _sessions.get(sid) is s
                new = s.events[sent:]
            for ev in new:
                yield f"id: {sent}\nevent: {ev['type']}\ndata: {json.dumps(ev)}\n\n"
                sent += 1
                idle = 0.0
            if not alive:
                yield "event: expired\ndata: {}\n\n"
                return
            await asyncio.sleep(0.5)
            idle += 0.5
            if idle >= 15:            # keep proxies and tunnels from closing the stream
                yield ": keep-alive\n\n"
                idle = 0.0

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})


@router.post("/{sid}/connect")
def phone_connect(sid: str, t: str = ""):
    s = _session(sid, t)
    if not s.connected:
        s.connected = True
        _emit(s, "phone_connected")
    return {"ok": True, "count": len(s.images), "max": MAX_IMAGES}


@router.post("/{sid}/images")
async def phone_image(sid: str, t: str = "", file: UploadFile = File(...)):
    s = _session(sid, t)
    ctype = (file.content_type or "").lower()
    if ctype not in ALLOWED_TYPES:
        raise HTTPException(415, "only JPEG, PNG or HEIC photos")
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "photo larger than 10 MB")
    with _lock:
        if len(s.images) >= MAX_IMAGES:
            raise HTTPException(409, "too many photos")
        s.images.append((data, ctype))
        n = len(s.images) - 1
        s.events.append({"type": "image", "n": n, "content_type": ctype})
    return {"n": n, "count": n + 1}


@router.post("/{sid}/done")
def phone_done(sid: str, t: str = ""):
    s = _session(sid, t)
    if not s.done:
        s.done = True
        _emit(s, "done", count=len(s.images))
    return {"ok": True}


@router.get("/{sid}/images/{n}")
def get_image(sid: str, n: int, t: str = ""):
    """Read once: the photo is dropped from the server as soon as the desktop has it."""
    s = _session(sid, t)
    with _lock:
        if not 0 <= n < len(s.images):
            raise HTTPException(404, "no such photo")
        item = s.images[n]
        if item is None:
            raise HTTPException(410, "photo already handed over")
        s.images[n] = None
    data, ctype = item
    return Response(content=data, media_type=ctype, headers={"Cache-Control": "no-store"})


@router.delete("/{sid}")
def delete_session(sid: str, t: str = ""):
    """The desktop has taken the photos over: forget the session and its photos now."""
    _session(sid, t)
    with _lock:
        _sessions.pop(sid, None)
    return {"ok": True}


def reset_for_tests() -> None:
    with _lock:
        _sessions.clear()
