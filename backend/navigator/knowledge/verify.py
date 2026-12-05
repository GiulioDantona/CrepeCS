"""Check that every citation quote occurs on its cited PDF page.

The PDFs are extracted with pdftotext (poppler) when it is installed, otherwise
with pypdf. Both sides are normalised: Unicode NFKC, soft hyphens removed, all
whitespace and dashes removed, case folded. Dashes go because line-break
hyphenation ("Auffrisch- impfung") and "16– 24" would otherwise never match.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import unicodedata
from functools import lru_cache
from pathlib import Path

_STRIP = re.compile(r"[\s\-\u2010\u2011\u2012\u2013\u2014\u2212\u00ad\u2022•]+")


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u00ad", "")
    return _STRIP.sub("", text).casefold()


@lru_cache(maxsize=None)
def page_text(pdf: str, page: int) -> str:
    if shutil.which("pdftotext"):
        out = subprocess.run(
            ["pdftotext", "-enc", "UTF-8", "-f", str(page), "-l", str(page), pdf, "-"],
            capture_output=True, check=True,
        )
        return out.stdout.decode("utf-8", errors="replace")
    from pypdf import PdfReader  # fallback

    return PdfReader(pdf).pages[page - 1].extract_text() or ""


def quote_on_page(pdf: Path, page: int, quote: str) -> bool:
    return normalise(quote) in normalise(page_text(str(pdf), page))
