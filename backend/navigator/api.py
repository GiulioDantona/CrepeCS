"""FastAPI app. Each request is handled in memory and forgotten: no database, and the
access log holds method, path, status and duration only (design §7). The one exception is
the phone upload session (upload.py): photos stay in this process's memory until the
desktop has fetched them, and never longer than 15 minutes, so run ONE worker.

    uvicorn navigator.api:app --workers 1        (from backend/)
"""
from __future__ import annotations

import datetime as dt
import logging
import time
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .booklet.demo import DEMO_IDS, demo_history, load_demo
from .booklet.normalise import UNCERTAIN_FLAGS, normalise_page
from .booklet.reader import ReaderUnavailable, read_page, reader_configured
from .booklet.series import series_labels
from .engine.models import FIRST_FORM_FACTS, VACCINES, Case
from .engine.pipeline import evaluate
from .envfile import load_env_file
from .intake import normalise_intake, read_intake
from .knowledge.loader import load_bundle
from .render import pdfdesign
from .render.briefing import briefing
from .render.explainer import explainer
from .render.handout import handout
from .render.text import LANGS, Renderer
from .upload import _base_url
from .upload import lifespan as upload_lifespan
from .upload import router as upload_router

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
BOOKLETS = ROOT / "Data" / "Vaccination_booklets"
HANDOUT_FONTS = ROOT / "pdf-design" / "fonts"
MAX_IMAGE = 15 * 1024 * 1024

log = logging.getLogger("navigator")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

# ANTHROPIC_API_KEY for the booklet reader may come from a git-ignored .env file (see README).
ENV_FILE = load_env_file(ROOT)
log.info("booklet reader: %s%s", "Claude configured" if reader_configured() else "no credentials, manual entry only",
         f" (.env: {ENV_FILE})" if ENV_FILE else "")

app = FastAPI(title="PointVaccin", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json",
              lifespan=upload_lifespan)
app.include_router(upload_router)


@app.middleware("http")
async def access_log(request: Request, call_next):
    """Method, path, status and duration only: never bodies, query strings or headers."""
    start = time.perf_counter()
    response = await call_next(request)
    log.info("%s %s %s %.0fms", request.method, request.url.path, response.status_code,
             (time.perf_counter() - start) * 1000)
    response.headers["Cache-Control"] = "no-store"
    return response


class EvaluateRequest(BaseModel):
    case: Case
    lang: str = "en"


def _lang(lang: str) -> str:
    return lang if lang in LANGS else "en"


@app.get("/api/meta")
def meta(lang: str = "en"):
    kb = load_bundle()
    lang = _lang(lang)
    msgs = {**kb.messages.get("en", {}), **kb.messages.get(lang, {})}
    return {
        "knowledge_version": kb.version,
        "data_frozen": kb.data["data_frozen"],
        "legal_regime": kb.data["legal_regime"],
        "languages": list(LANGS),
        "lang": lang,
        "cantons": [{"id": c, "name": g["name"]} for c, g in sorted(kb.canton_general.items())],
        "vaccines": list(VACCINES),
        "first_form_facts": list(FIRST_FORM_FACTS),
        "messages": msgs,
        "demo_cases": [{"id": cid, "label": load_demo(cid)["label"]} for cid in DEMO_IDS],
        "reader_available": reader_configured(),
        "uncertain_flags": sorted(UNCERTAIN_FLAGS),
        "today": dt.date.today().isoformat(),
    }


@app.post("/api/evaluate")
def api_evaluate(req: EvaluateRequest):
    kb = load_bundle()
    t0 = time.perf_counter()
    ev = evaluate(req.case, kb)
    out = Renderer(kb, _lang(req.lang)).evaluation(ev)
    # Dose numbering for the booklet review (display only, see booklet/series.py).
    out["series"] = [] if req.case.history == "no-booklet" else series_labels(req.case.history)
    out["server_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return out


@app.post("/api/explainer")
def api_explainer(req: EvaluateRequest):
    """Re-evaluates the case on the server, so the printed text always matches the rules."""
    kb = load_bundle()
    ev = evaluate(req.case, kb)
    return explainer(ev, Renderer(kb, _lang(req.lang)))


class HandoutRequest(EvaluateRequest):
    pharmacy: dict[str, str] = {}      # name, address, phone, web (Settings panel)
    advisor: dict[str, str] = {}       # name, role


def _handout(req: HandoutRequest, request: Request) -> tuple[str, int]:
    kb = load_bundle()
    ev = evaluate(req.case, kb)
    data = handout(ev, Renderer(kb, _lang(req.lang)), req.case, req.pharmacy, req.advisor)
    return pdfdesign.render(data, f"{_base_url(request)}/handout-fonts")


@app.post("/api/handout", response_class=HTMLResponse)
def api_handout(req: HandoutRequest, request: Request):
    """A4 handout (pdf-design/ template) as HTML; the browser prints it to PDF."""
    html, pages = _handout(req, request)
    return HTMLResponse(html, headers={"X-Handout-Pages": str(pages)})


@app.post("/api/handout.pdf")
def api_handout_pdf(req: HandoutRequest, request: Request):
    """Direct PDF download, only where Playwright and Chromium are installed (optional)."""
    import importlib.util
    import tempfile

    if importlib.util.find_spec("playwright") is None:
        return JSONResponse(status_code=501, content={"error": "playwright-not-installed"})
    html, _ = _handout(req, request)
    with tempfile.TemporaryDirectory() as tmp:
        src, pdf = Path(tmp) / "handout.html", Path(tmp) / "handout.pdf"
        src.write_text(html, encoding="utf-8")
        overflow = pdfdesign.module().render_pdf(src, pdf, str(Path(tmp) / "page"))
        data = pdf.read_bytes()
    headers = {"Content-Disposition": 'attachment; filename="Impfstatus.pdf"'}
    if overflow:
        headers["X-Handout-Overflow"] = ",".join(str(o["page"]) for o in overflow)
    return Response(data, media_type="application/pdf", headers=headers)


class BriefingRequest(EvaluateRequest):
    pharmacy: dict[str, str] = {}      # name (Settings panel)
    confirmed: list[str] = []          # booklet entries the assistant checked against the booklet
    manual: list[str] = []             # booklet entries typed in by hand
    note: str = Field("", max_length=2000)   # the assistant's handover note, printed, never stored


@app.post("/api/briefing", response_class=HTMLResponse)
def api_briefing(req: BriefingRequest, request: Request):
    """Pharmacist briefing (pdf-design/templates/briefing.html.j2), in the language
    of the screen; the browser prints it. Built from the case on every request, never stored."""
    kb = load_bundle()
    ev = evaluate(req.case, kb)
    data = briefing(ev, Renderer(kb, _lang(req.lang)), req.case, req.pharmacy, req.confirmed, req.manual, req.note)
    return HTMLResponse(pdfdesign.render_briefing(data, _base_url(request)))


@app.post("/api/read-booklet")
async def api_read_booklet(
    image: UploadFile = File(...),
    dob: dt.date = Form(...),
    reference_date: dt.date | None = Form(None),
    page: str = Form("p1"),
):
    data = await image.read()
    if len(data) > MAX_IMAGE:
        raise HTTPException(413, "image too large")
    media = image.content_type if image.content_type in ("image/jpeg", "image/png", "image/webp") else "image/jpeg"
    ref = reference_date or dt.date.today()
    try:
        # The read blocks for up to a minute or two: run it in a thread so the one worker
        # keeps serving other pages, the phone upload and the rest of the screens meanwhile.
        raw = await run_in_threadpool(read_page, data, media)
    except ReaderUnavailable as e:
        return JSONResponse(status_code=503, content={"error": "reader-unavailable", "detail": str(e)})
    kb = load_bundle()
    doses = normalise_page(raw.entries, page, dob, ref, kb)
    return {"raw": [e.model_dump() for e in raw.entries], "doses": [d.model_dump(mode="json") for d in doses]}


@app.post("/api/read-intake")
async def api_read_intake(image: UploadFile = File(...), reference_date: dt.date | None = Form(None)):
    """A photo of the filled paper questionnaire -> the visit fields Claude read with certainty."""
    data = await image.read()
    if len(data) > MAX_IMAGE:
        raise HTTPException(413, "image too large")
    media = image.content_type if image.content_type in ("image/jpeg", "image/png", "image/webp") else "image/jpeg"
    try:
        raw = await run_in_threadpool(read_intake, data, media)
    except ReaderUnavailable as e:
        return JSONResponse(status_code=503, content={"error": "reader-unavailable", "detail": str(e)})
    kb = load_bundle()
    return normalise_intake(raw, reference_date or dt.date.today(), set(kb.canton_general))


@app.get("/api/demo/{cid}")
def api_demo(cid: str, reference_date: dt.date | None = None):
    if cid not in DEMO_IDS:
        raise HTTPException(404, "unknown demo case")
    kb = load_bundle()
    ref = reference_date or dt.date.today()
    case, doses = demo_history(cid, ref, kb)
    return {
        "id": cid, "label": case["label"], "dob": case["dob"], "canton": case["canton"],
        "pages": [{"image": f"/booklets/{p['image']}", "raw": p["entries"]} for p in case["pages"]],
        "doses": [d.model_dump(mode="json") for d in doses],
    }


@app.get("/api/health")
def health():
    return {"ok": True}


if HANDOUT_FONTS.exists():
    app.mount("/handout-fonts", StaticFiles(directory=HANDOUT_FONTS), name="handout-fonts")

if BOOKLETS.exists():
    app.mount("/booklets", StaticFiles(directory=BOOKLETS), name="booklets")

if FRONTEND.exists():
    @app.get("/")
    def index():
        return FileResponse(FRONTEND / "index.html")

    @app.get("/m/{sid}")
    def phone_page(sid: str):
        """Phone upload page opened from the QR code (the token is checked by the API calls)."""
        return FileResponse(FRONTEND / "m.html")

    app.mount("/", StaticFiles(directory=FRONTEND), name="frontend")
