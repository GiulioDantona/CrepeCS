"""Check that every citation quote occurs on its cited PDF page.

The PDFs are always extracted with pypdf, pinned to one version in pyproject.toml.
Text readers order multi-column pages and tables differently (pdftotext 26.11 splits
the D01 p.21 quote around Table 4), and the result of the check is written into the
bundle, so a machine-dependent reader made the bundle version differ from machine to
machine (Giulio, 05.12.2026). Both sides are normalised: Unicode NFKC, soft hyphens
removed, all whitespace and dashes removed, case folded. Dashes go because line-break
hyphenation ("Auffrisch- impfung") and "16– 24" would otherwise never match.
"""
from __future__ import annotations

import re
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
    from pypdf import PdfReader

    return PdfReader(pdf).pages[page - 1].extract_text() or ""


def quote_on_page(pdf: Path, page: int, quote: str) -> bool:
    return normalise(quote) in normalise(page_text(str(pdf), page))
