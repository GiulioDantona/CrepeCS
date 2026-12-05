"""B1-B5 demo transcriptions: what the reader returns for the fictional booklets, used when no
API key is set and by the golden tests. They go through the same normaliser as live reads."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from ..engine.models import Dose
from ..knowledge.loader import Bundle
from .normalise import normalise_page
from .schema import RawEntry

DEMO_DIR = Path(__file__).parent / "demo"
DEMO_IDS = ("B1", "B2", "B3", "B4", "B5")


def load_demo(cid: str) -> dict:
    if cid not in DEMO_IDS:
        raise KeyError(cid)
    return json.loads((DEMO_DIR / f"{cid}.json").read_text(encoding="utf-8"))


def demo_history(cid: str, ref: dt.date, kb: Bundle) -> tuple[dict, list[Dose]]:
    case = load_demo(cid)
    dob = dt.date.fromisoformat(case["dob"])
    doses: list[Dose] = []
    for i, page in enumerate(case["pages"]):
        doses += normalise_page([RawEntry(**e) for e in page["entries"]], f"{cid}p{i + 1}", dob, ref, kb)
    return case, doses
