"""What the vision model returns: a verbatim transcription, nothing interpreted.

The schema has no fields for names, addresses, doctors or stamps, so no personal
data comes back from the model (design §5).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RawEntry(BaseModel):
    section: str = Field(description="Section header of the page or table the row is in, as printed (e.g. 'Tetanus / Diphtherie', 'Andere Impfungen')")
    date_text: str = Field(description="Date exactly as written, e.g. '3.4/5', '19/1.16', '1977', '?.06.2013'. Empty string if none")
    date_certain: bool = Field(default=True, description="True only if every digit of the date is read with high confidence; false means the pharmacist enters the date")
    date_candidates: list[str] = Field(default=[], description="If digits can be read more than one way: every plausible reading as dd.mm.yyyy. Otherwise empty")
    product_text: str = Field(description="Vaccine or product name exactly as written or printed on the sticker")
    lot: str | None = Field(default=None, description="Lot number if written or on a sticker")
    sticker_expiry: str | None = Field(default=None, description="Expiry printed on a sticker (e.g. '08.2016'), else null")
    dose_text: str | None = Field(default=None, description="Dose marking as written, e.g. '1/2', '1re dose', 'Booster', '2x'")
    dose_certain: bool = Field(default=True, description="True if the dose marking is read with high confidence or there is none")
    annotations: str | None = Field(default=None, description="Any other note on the row as written, e.g. 'lt. Pat.', 'recopié', '(Reise)'")
    source: Literal["sticker", "handwriting", "printed"] = "handwriting"
    legibility: Literal["clear", "unsure", "illegible"] = "clear"


class RawPage(BaseModel):
    entries: list[RawEntry]
