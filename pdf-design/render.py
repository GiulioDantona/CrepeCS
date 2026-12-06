"""Render the vaccination status handout: JSON case -> HTML -> PDF (+ PNG previews).

Usage:
    python render.py data/sample_meier.json            # writes out/<name>.html/.pdf/.png
    python render.py data/sample_meier.json --no-pdf   # HTML only

The template stays dumb on purpose: all wording decisions (summary sentence,
ordering, page split) are deterministic rules in this file, never an LLM.

Language: the case names it in document.lang (de, fr, en, it). The case carries the
content in that language; the words the template and this file add (section titles,
table heads, status labels, lead sentences, page numbers) come from labels/<lang>.json.
The template itself contains no words, so a page can never mix two languages.
"""
import argparse
import io
import json
import os
import re
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).parent
LABELS_DIR = ROOT / "labels"
LANGS = ("de", "fr", "en", "it")

# Urgency order for the five statuses (their labels are status.<id> in labels/<lang>.json).
STATUS_ORDER = ["due", "clarify", "optional", "current", "not_recommended"]

# Page budget for detail blocks: a full block weighs 3, a compact one 1.
# Capacity per page is conservative; the overflow check below catches misses.
BLOCK_WEIGHT = {"full": 3, "compact": 1}
PAGE_CAPACITY = 5
LAST_PAGE_RESERVE = 1  # timeline + closing need room on the last page
TIMELINE_MAX_COLS = 5  # more stops wrap into a second timeline row (one more block weight)


def load_labels(lang):
    """The template's own words in one language. Unknown language: error, never a fallback."""
    if lang not in LANGS:
        raise ValueError(f"handout language must be one of {LANGS}, got {lang!r}")
    return json.loads((LABELS_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def translator(labels):
    """t(key, **params) for the template. A missing key raises instead of printing the key."""
    def t(key, **params):
        return labels[key].format(**params)
    return t


def summary_sentences(items, labels):
    """Build the lead paragraph from rules, so it always matches the list."""
    out = [it["summary"] for it in items if it["status"] in ("due", "clarify") and it.get("summary")]
    n_due = sum(it["status"] == "due" for it in items)
    if n_due == 0:
        out.insert(0, labels["lead.none_due"])
    if any(it["status"] == "current" for it in items):
        out.append(labels["lead.rest_current"])
    return out


def split_detail_pages(details):
    """Greedy split of detail blocks into pages, keeping room on the last page."""
    pages, cur, used = [], [], 0
    for d in details:
        w = BLOCK_WEIGHT.get(d.get("size", "full"), 3)
        if cur and used + w > PAGE_CAPACITY:
            pages.append(cur)
            cur, used = [], 0
        cur.append(d)
        used += w
    if cur:
        pages.append(cur)
    if pages and sum(BLOCK_WEIGHT[d["size"]] for d in pages[-1]) > PAGE_CAPACITY - LAST_PAGE_RESERVE:
        # move the last block to a fresh page so timeline and closing fit
        if len(pages[-1]) > 1:
            pages.append([pages[-1].pop()])
    return pages or [[]]


def qr_svg(url):
    """Small vector QR code (no raster, prints sharp)."""
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return ""
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, border=0)
    buf = io.BytesIO()
    img.save(buf)
    svg = buf.getvalue().decode()
    svg = re.sub(r"<\?xml[^>]*\?>", "", svg)
    svg = re.sub(r'width="[^"]*" height="[^"]*"', "", svg, count=1)
    return svg.replace('fill="#000000"', 'fill="#15191d"')


def timeline_cols(timeline):
    """Stops per timeline row: at most TIMELINE_MAX_COLS, rows balanced (8 stops -> 4 + 4)."""
    n = max(len(timeline), 1)
    rows = -(-n // TIMELINE_MAX_COLS)
    return -(-n // rows)


def build_context(case):
    labels = load_labels(case["document"]["lang"])
    items = sorted(case["items"], key=lambda it: STATUS_ORDER.index(it["status"]))
    counts = {s: sum(it["status"] == s for it in items) for s in STATUS_ORDER}
    detail_pages = split_detail_pages(case.get("details", []))
    detail_page_of = {d.get("id"): i + 2 for i, chunk in enumerate(detail_pages) for d in chunk}
    # Record table: most recent entry first.
    record = sorted(case.get("record", []),
                    key=lambda r: tuple(reversed([int(x) for x in r["date"].split(".")])), reverse=True)
    ctx = dict(case)
    ctx.update(
        record=record,
        detail_page_of=detail_page_of,
        n_uncertain=sum(bool(r.get("uncertain")) for r in case.get("record", [])),
        items=items,
        counts=counts,
        legend_order=STATUS_ORDER,
        t=translator(labels),
        status_labels={s: labels[f"status.{s}"] for s in STATUS_ORDER},
        summary_sentences=summary_sentences(items, labels),
        detail_pages=detail_pages,
        timeline_cols=timeline_cols(case.get("timeline", [])),
        timeline_has_doctor=any(s.get("doctor") for s in case.get("timeline", [])),
        page_count=1 + len(detail_pages),
        qr_svg=qr_svg(case.get("qr_url", "")),
        font_dir="../fonts",
    )
    return ctx


def build_briefing_context(case):
    """Context for templates/briefing.html.j2, the one-page pharmacist briefing.

    Same rule as the handout: the case carries the content in one language, the template's
    own words (brief.*) come from labels/<lang>.json.
    """
    ctx = dict(case)
    ctx.update(t=translator(load_labels(case["document"]["lang"])), font_dir="../fonts")
    return ctx


def render_html(case, out_html):
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(["html", "j2"]))
    html = env.get_template("impfstatus.html.j2").render(**build_context(case))
    out_html.write_text(html, encoding="utf-8")
    return out_html


def render_pdf(out_html, out_pdf, out_png_prefix):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        # CHROME_PATH: a system Chrome/Chromium; unset = Playwright's bundled Chromium.
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
        page = browser.new_page(viewport={"width": 900, "height": 1200}, device_scale_factor=2)
        page.goto(out_html.resolve().as_uri())
        page.wait_for_load_state("networkidle")
        page.evaluate("document.fonts.ready")

        # Overflow guard: a page whose content is taller than A4 is a layout bug.
        overflow = page.evaluate(
            """() => [...document.querySelectorAll('.page')].map((p, i) => {
                 const body = p.querySelector('.page-body');
                 return {page: i + 1, over: body.scrollHeight - body.clientHeight};
               }).filter(x => x.over > 1)"""
        )
        for o in overflow:
            print(f"WARNING: page {o['page']} overflows by {o['over']}px", file=sys.stderr)

        for i, el in enumerate(page.query_selector_all(".page"), start=1):
            el.screenshot(path=f"{out_png_prefix}-p{i}.png")
        page.emulate_media(media="print")
        page.pdf(path=str(out_pdf), prefer_css_page_size=True, print_background=True)
        browser.close()
    return overflow


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case", type=Path)
    ap.add_argument("--no-pdf", action="store_true")
    args = ap.parse_args()

    case = json.loads(args.case.read_text(encoding="utf-8"))
    stem = "Impfstatus_" + case["person"]["name"].split()[-1]
    out_dir = ROOT / "out"
    out_dir.mkdir(exist_ok=True)
    out_html = render_html(case, out_dir / f"{stem}.html")
    print("HTML:", out_html)
    if not args.no_pdf:
        render_pdf(out_html, out_dir / f"{stem}.pdf", out_dir / stem)
        print("PDF: ", out_dir / f"{stem}.pdf")


if __name__ == "__main__":
    main()
