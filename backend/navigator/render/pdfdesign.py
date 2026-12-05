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
