"""Load the print template code in pdf-design/render.py without copying it.

pdf-design/ is a folder of scripts, not a package, so it is imported by path once.
"""
from __future__ import annotations

import importlib.util
from functools import lru_cache
from pathlib import Path
from types import ModuleType

PDF_DESIGN = Path(__file__).resolve().parents[3] / "pdf-design"


@lru_cache(maxsize=1)
def module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("pdf_design_render", PDF_DESIGN / "render.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {PDF_DESIGN / 'render.py'}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def qr_svg(url: str) -> str:
    """Vector QR code as SVG markup ("" if the qrcode package is missing)."""
    return module().qr_svg(url)


# The last page also carries the timeline, the booklet record and the closing. render.py
# reserves room for the first two only; a long record, or a timeline that wraps into a
# second row, needs more, counted in block weights.
RECORD_ROWS_PER_WEIGHT = 6


def fit_last_page(ctx: dict, mod: ModuleType) -> None:
    """Move detail blocks off the last page until the record fits next to them.

    With a single full block (e.g. B1: TBE only) the closing sections start a page of
    their own, as in the reference layout. Page links and the page count are recomputed.
    """
    pages = ctx["detail_pages"]
    rows = len(ctx["record"]) + sum(bool(r.get("note")) for r in ctx["record"])
    timeline = ctx.get("timeline") or []
    tl_rows = -(-len(timeline) // ctx["timeline_cols"]) if timeline else 1
    extra = mod.LAST_PAGE_RESERVE + (tl_rows - 1) + -(-rows // RECORD_ROWS_PER_WEIGHT)

    def need(chunk: list) -> int:
        return sum(mod.BLOCK_WEIGHT.get(d.get("size", "full"), 3) for d in chunk) + extra

    while pages[-1] and need(pages[-1]) > mod.PAGE_CAPACITY:
        if len(pages[-1]) > 1:
            pages.append([pages[-1].pop()])
        else:
            pages.append([])
    ctx["detail_page_of"] = {d.get("id"): i + 2 for i, chunk in enumerate(pages) for d in chunk}
    ctx["page_count"] = 1 + len(pages)


def render(case: dict, font_dir: str) -> tuple[str, int]:
    """Case JSON -> handout HTML with the unchanged template; returns (html, page count).

    build_context() and the template come from pdf-design/; build_context() also picks the
    template's own words for case["document"]["lang"]. Two context values are set here:
    the font URL, and booklet entries without a readable date, which its date sort cannot
    handle and which go last.
    """
    from jinja2 import Environment, FileSystemLoader, select_autoescape

    mod = module()
    undated = [r for r in case.get("record", []) if not r.get("date")]
    ctx = mod.build_context({**case, "record": [r for r in case.get("record", []) if r.get("date")]})
    ctx["record"] = ctx["record"] + undated
    fit_last_page(ctx, mod)
    ctx["n_uncertain"] = sum(bool(r.get("uncertain")) for r in ctx["record"])
    ctx["font_dir"] = font_dir
    env = Environment(loader=FileSystemLoader(PDF_DESIGN / "templates"), autoescape=select_autoescape(["html", "j2"]))
    return env.get_template("impfstatus.html.j2").render(**ctx), ctx["page_count"]


def render_briefing(data: dict, base_url: str) -> str:
    """Briefing data (render/briefing.py) -> the pharmacist briefing HTML (one flowing page).
    base_url: the app's address, for the logo (the page opens in a blank print window)."""
    from jinja2 import Environment, FileSystemLoader, select_autoescape

    ctx = module().build_briefing_context(data)
    ctx["base"] = base_url.rstrip("/")
    env = Environment(loader=FileSystemLoader(PDF_DESIGN / "templates"), autoescape=select_autoescape(["html", "j2"]))
    return env.get_template("briefing.html.j2").render(**ctx)
