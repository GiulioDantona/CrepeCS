"""Booklet reader: one page photo -> verbatim rows (vision model, structured output).

The model only transcribes. It never decides a status, a date it cannot read, or a
vaccine it cannot see: the normaliser and the engine do that. A date or dose number it is
not highly sure of is marked uncertain and left empty for the pharmacist to enter by hand.
Credentials: ANTHROPIC_API_KEY (environment or a .env file, see envfile.py). Without them the
reader is unavailable and the page falls back to manual entry or the B1-B5 demo data.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from .schema import RawPage

log = logging.getLogger("navigator")

MODEL = "claude-opus-5-5"
# Thinking and the JSON answer share this cap. A double page should need far less (roughly
# 5-15k tokens, not yet measured); a read that reaches 64k is stuck, not long.
MAX_TOKENS = 64000
# The pharmacist waits at the counter: after this many seconds the page goes to manual entry.
TIME_LIMIT = 120.0
_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="reader")

PROMPT = """You are transcribing one photographed double page of a Swiss vaccination booklet \
(Impfausweis / carnet de vaccination / libretto delle vaccinazioni).

Each page has a printed section header that names the vaccine (in German, French or Italian), \
and a table with the columns date, vaccine / product / lot, and stamp and signature.

Return one entry per written or stickered row, exactly as written. Rules:
- section: the printed header of the table the row belongs to, as printed.
- date_text: the date exactly as written, keeping the separators ("3.4/5", "19/1.16", "1977", "?.06.2013").
  Never complete a missing day, month or year. A month written as a word or a Roman numeral \
("3. April 2015", "1er avril 15", "3.IV.2015") is copied as written, never turned into digits; the \
normaliser reads it. Copy the order of day and month as written, even if it looks swapped.
- One box with several dates (a series written into one row, often with one product name or \
sticker): return one entry per date, in the order written, each with the same section and product. \
If the box marks each date with a dose number, put it in that entry's dose_text.
- date_certain: true only if you are highly confident (95 % or more) of every digit of the date as \
written. If any digit is faded, smudged, overwritten, cut off or could be another digit, set it to false. \
Never guess, and never correct a reading to fit the other rows, the sticker or the birth year: when \
date_certain is false, the pharmacist checks the booklet and enters the date by hand.
- date_candidates: only when date_certain is false and the digits can honestly be read in more than one \
way, list each reading as dd.mm.yyyy (shown to the pharmacist as a hint, never used as the date). \
Otherwise leave it empty.
- product_text: the product or vaccine name exactly as written or printed on the sticker.
- lot and sticker_expiry: as printed on a sticker, else null.
- dose_text: dose markings such as "1/2", "2. Dosis", "1re dose", "dose 2", "Booster", "Rappel", "2x".
- dose_certain: true if the dose marking is read with high confidence (95 % or more) or there is none; \
false if its number could be another number. Never guess.
- annotations: any other note on the row, verbatim (for example "lt. Pat.", "recopié", "(Reise)", "Auffrischung").
- source: sticker, handwriting or printed.
- legibility: clear, unsure (faded, smudged or ambiguous) or illegible.
Skip empty rows. Do not transcribe names, birth dates, addresses, doctors, stamps or signatures. \
If a row is too faded to read, still return it with legibility "illegible" and the parts you can read."""

SCHEMA = {
    "type": "object",
    "properties": {
        "entries": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "section": {"type": "string"},
                    "date_text": {"type": "string"},
                    "date_certain": {"type": "boolean"},
                    "date_candidates": {"type": "array", "items": {"type": "string"}},
                    "product_text": {"type": "string"},
                    "lot": {"type": ["string", "null"]},
                    "sticker_expiry": {"type": ["string", "null"]},
                    "dose_text": {"type": ["string", "null"]},
                    "dose_certain": {"type": "boolean"},
                    "annotations": {"type": ["string", "null"]},
                    "source": {"type": "string", "enum": ["sticker", "handwriting", "printed"]},
                    "legibility": {"type": "string", "enum": ["clear", "unsure", "illegible"]},
                },
                "required": ["section", "date_text", "date_certain", "date_candidates", "product_text", "lot",
                             "sticker_expiry", "dose_text", "dose_certain", "annotations", "source", "legibility"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["entries"],
    "additionalProperties": False,
}


class ReaderUnavailable(Exception):
    """No credentials, refusal, timeout or an unreadable answer: fall back to manual entry."""


def reader_configured() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or os.environ.get("ANTHROPIC_PROFILE"))


def read_page(image: bytes, media_type: str = "image/jpeg") -> RawPage:
    text = ask_claude(image, media_type, PROMPT, SCHEMA)
    try:
        return RawPage.model_validate(json.loads(text))
    except (ValueError, TypeError) as e:
        raise ReaderUnavailable("the booklet reader returned an unreadable answer") from e


def ask_claude(image: bytes, media_type: str, prompt: str, schema: dict) -> str:
    """One photo + one prompt -> JSON text that matches the schema (structured output)."""
    try:
        import anthropic
    except ImportError as e:  # pragma: no cover
        raise ReaderUnavailable("anthropic SDK not installed") from e
    # The SDK reads ANTHROPIC_API_KEY (or an `ant auth login` profile) from the environment.
    # Streamed, so the SDK timeout only bounds a silence; TIME_LIMIT bounds the whole read.
    client = anthropic.Anthropic(timeout=TIME_LIMIT, max_retries=1)
    content = [
        {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                     "data": base64.standard_b64encode(image).decode("ascii")}},
        {"type": "text", "text": prompt},
    ]
    future = _POOL.submit(_stream_reply, client, content, schema, time.monotonic() + TIME_LIMIT)
    try:
        response = future.result(timeout=TIME_LIMIT)
    except (FutureTimeout, anthropic.APITimeoutError) as e:
        raise ReaderUnavailable("the reader took too long, enter the answers by hand") from e
    except anthropic.AuthenticationError as e:
        raise ReaderUnavailable("no valid credentials for the reader") from e
    except anthropic.RateLimitError as e:
        raise ReaderUnavailable("the reader is busy, try again or enter the answers by hand") from e
    except anthropic.APIStatusError as e:
        raise ReaderUnavailable(f"the reader returned an error ({e.status_code})") from e
    except anthropic.APIConnectionError as e:
        raise ReaderUnavailable("the reader could not be reached") from e
    if response.stop_reason == "refusal":
        raise ReaderUnavailable("the reader declined this image")
    if response.stop_reason == "max_tokens":
        raise ReaderUnavailable("the page had too much to read at once")
    text = next((b.text for b in response.content if b.type == "text"), None)
    if not text:
        raise ReaderUnavailable("the reader returned no answer")
    return text


def _stream_reply(client, content: list, schema: dict, deadline: float):
    """Runs in _POOL. Stops at the first event after the deadline: leaving the `with` block
    closes the connection, so a read the caller has given up on does not keep generating."""
    started = time.monotonic()
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        # High effort: reading every digit right matters more than speed here.
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": content}],
    ) as stream:
        for _event in stream:
            if time.monotonic() > deadline:
                raise ReaderUnavailable("the reader took too long, enter the answers by hand")
        response = stream.get_final_message()
    # Token count only, never content: this is how MAX_TOKENS gets checked against real pages.
    log.info("reader: %d output tokens, %.0f s, stop %s",
             response.usage.output_tokens, time.monotonic() - started, response.stop_reason)
    return response
