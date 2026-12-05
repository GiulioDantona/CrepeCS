"""Load the compiled knowledge bundle (read-only, loaded once)."""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

BUNDLE = Path(__file__).resolve().parents[3] / "knowledge" / "knowledge.bundle.json"


class Bundle:
    def __init__(self, data: dict):
        self.data = data
        self.version: str = data["knowledge_version"]
        self.citations: dict = data["citations"]
        self.cantons: dict = data["cantons"]
        self.canton_general: dict = data["canton_general"]
        self.risk_lists: dict = data["risk_lists"]
        self.brands: list = data["brands"]
        self.messages: dict = data["messages"]
        self.sources: dict = data["sources"]
        self._brand_index = None

    def canton_rule(self, canton: str, vaccine: str) -> dict:
        return self.cantons[canton][vaccine]

    def canton_flags(self, canton: str) -> dict:
        return self.canton_general[canton].get("flags") or {}

    @property
    def brand_index(self) -> list[tuple[str, dict]]:
        """(normalised name, brand record), longest names first."""
        if self._brand_index is None:
            idx = []
            for rec in self.brands:
                for name in rec["names"]:
                    idx.append((norm_product(name), rec))
            idx.sort(key=lambda t: -len(t[0]))
            self._brand_index = idx
        return self._brand_index


def norm_product(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("®", "").lower()
    return re.sub(r"[^a-z0-9+]", "", text)


@lru_cache(maxsize=1)
def load_bundle(path: str | None = None) -> Bundle:
    p = Path(path) if path else BUNDLE
    return Bundle(json.loads(p.read_text(encoding="utf-8")))
