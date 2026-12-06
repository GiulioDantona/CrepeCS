# Impfstatus handout: print template

Turns one structured case (JSON) into a 3-page A4 handout the pharmacy gives to the client.
Sample: booklet B1 (Laura Meier, ZH), fictional data.

```
python render.py data/sample_meier.json      # -> out/Impfstatus_Meier.html / .pdf / -p1.png ...
```
Needs `jinja2`, `playwright` (Chromium) and optionally `qrcode`. Edit the Chrome path in `render_pdf()` if needed.

## Core rule: the LLM never touches the layout

| Layer | Who produces it | Where |
|---|---|---|
| Layout, spacing, type, colour | Fixed, designed once | `templates/impfstatus.html.j2` (tokens at the top) |
| Per-vaccine texts (Warum? Wie? Was kann passieren? Kosten?) | Written once from the official sources, reviewed | content library → `details[]`, `items[].detail` |
| Case values (dates, status, canton, coverage) | Rule engine (logic table) | `items[]`, `record[]`, `timeline[]` |
| Lead sentence, ordering, page split, page links | Deterministic rules | `render.py` |
| OCR of the booklet | Model, then confirmed by a human | `record[]` with `uncertain: true` + `note` |

If the backend fills the JSON, the output always looks the same.

## Language

`document.lang` (`de | fr | en | it`) is required. The case carries its content in that language; the words the template adds (section titles, table heads, status labels, lead sentences, page numbers) come from `labels/<lang>.json` via `t("key")`. The template contains no literal words, so a page cannot mix languages. A new word goes into all four label files.

## Second template: pharmacist briefing

`templates/briefing.html.j2` is a short briefing (one or two sheets) for the pharmacist who takes a client over from an assistant (not for the client). It looks like the app's screens, not like this handout: colours, font stack, logo, status marks and callout from `frontend/app.css` (Marek, 06.12.2026); the logo loads from the app (`base` = its address, set by `render_briefing()`). Same language rule: its own words are the `brief.*` keys in `labels/<lang>.json`, `build_briefing_context()` in `render.py` adds `t()`. It flows instead of using fixed A4 boxes, so it runs onto a second sheet when it needs to (readable spacing comes first). The backend fills it from `backend/navigator/render/briefing.py` (`document`, `pharmacy`, `person`, `note`, `check[]`, `decisions[]`, `answers[]`, `record[]`).

## Data model (see `data/sample_meier.json`)

- `items[]`: one row per vaccine on page 1. `status` ∈ `due | clarify | optional | current | not_recommended`. `summary` (due/clarify only) feeds the lead sentence. `detail_id` links to a detail block, and the "Mehr auf Seite X" link is computed.
- `details[]`: question-headed blocks. `size: full | compact` drives pagination (weight 3 / 1, capacity 5 per page).
- `record[]`: every booklet entry read, for the audit table on the last page (sorted newest first by `render.py`). Mark unreadable values with `uncertain` + `note`.
- `timeline[]`, `sources[]`, `advisor`, `pharmacy`, `qr_url`.

`render.py` prints `WARNING: page N overflows` if a block is too long. Shorten the text in the library, never shrink the type.

## Design decisions

1. **Sender is the pharmacy, not GSK and not the government.** Same layout discipline as BAG leaflets, but no Swiss cross and no federal identity. No pharma logo or brand names in the advice either (public advertising of prescription medicines is restricted). Brand names appear only where they are a transcription of the booklet.
2. **Swiss grid.** A narrow label column on the left (section names, status) and content on the right. Everything aligns to two vertical lines.
3. **One typeface, one accent.** Source Sans 3 (humanist sans, close to the federal Frutiger, open licence). Petrol blue `#0b4f6c` is used only for "due" and the action. Everything else is black and greys.
4. **Status works in black and white.** Shape + word, never colour alone: filled dot = due, dashed circle = to clarify, open circle = optional, tick = up to date, dash = not needed.
5. **Answer first.** Page 1 opens with one plain sentence ("what does this mean for me"), then the full list sorted by urgency.
6. **Questions as headings** (Warum für Sie? Wie läuft es ab? Was kann passieren? Was kostet es?). Benefit before risks. Side effects ordered common → rare, as BAG does.
7. **Trust is shown, not claimed.** Every booklet entry as it was read, the uncertain one flagged, sources with dates, a signature line.
8. **Readability.** 10.5 pt body, 14.5 pt lead, left aligned, no justification, tabular figures for dates, short sentences, "Sie" form.
