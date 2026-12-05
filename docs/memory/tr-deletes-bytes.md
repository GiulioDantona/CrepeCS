---
name: tr-deletes-bytes
description: "Mistake: `tr -d '\\302\\255'` deletes bytes, not the soft hyphen, and corrupts UTF-8 in the PDF text; strip Unicode characters in Python"
metadata:
  type: feedback
---

On 2026-12-05, while checking the D01 PDF text, Claude ran `tr -d '\302\255'` to remove soft hyphens (U+00AD). `tr` works per byte, so it removed every 0xC2 and 0xAD byte and broke other UTF-8 characters (ä, °, ≥…), and the next Python read failed with a UnicodeDecodeError.

**Why:** the official PDFs in Data/ contain soft hyphens and other non-ASCII text; byte tools mangle them.

**How to apply:** remove or normalise Unicode characters in Python (`s.replace('­', '')`, `unicodedata.normalize('NFKC', s)`), never with `tr`. Relevant to the quote-verification step in [[design-review]].
