"""Quotes are checked at compile time (navigator.knowledge.compile fails on a missing quote);
here: every citation id used anywhere exists, and the bundle is current."""
import re
from pathlib import Path

from navigator.knowledge.compile import build

ENGINE = Path(__file__).resolve().parents[1] / "navigator" / "engine"


def test_cited_ids_exist(kb):
    ids = set()
    for p in ENGINE.glob("*.py"):
        ids |= set(re.findall(r"\"(D0[1-5]-p\d+-[a-z0-9-]+)\"", p.read_text(encoding="utf-8")))
    missing = sorted(i for i in ids if i not in kb.citations)
    assert not missing, missing


def test_bundle_is_current(kb):
    res = build()
    assert not res["errors"], res["errors"]
    assert res["bundle"]["knowledge_version"] == kb.version, "run python -m navigator.knowledge.compile"
