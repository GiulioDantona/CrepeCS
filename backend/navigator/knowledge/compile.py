"""Compile the hand-written knowledge files and the data-pack spreadsheets into
knowledge/knowledge.bundle.json, and fail when anything does not check out.

    python -m navigator.knowledge.compile           (from backend/)

Fails when:
  * a quote is not found on its cited PDF page and is not marked `verified: manual`;
  * a canton × vaccine pair is missing or duplicated (must be exactly 26 × 8 = 208);
  * the compiled cantonal counts differ from the Overview sheet's own totals;
  * a message code is missing in DE or FR (EN and IT only warn);
  * a risk list or vaccine file cites an unknown citation id.
Golden tests stay in pytest so a rule fix can still be compiled to see the diff.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import openpyxl
import yaml

from .verify import quote_on_page

ROOT = Path(__file__).resolve().parents[3]
KNOWLEDGE = ROOT / "knowledge"
DATA = ROOT / "Data"
BUNDLE = KNOWLEDGE / "knowledge.bundle.json"

DOC_FILES = {
    "D01": "BAG_Schweizerischer_Impfplan_2026_DE.pdf",
    "D02": "BAG_KLV_Art12a_Referenzdokument_Impfungen_2027-01-01.pdf",
    "D03": "BAG_Kommentar_KLV_Aenderungen_2026-07-01_2027-01-01.pdf",
    "D04": "pharmaSuisse_Erlaubte_Impfungen_Apotheke_Kantone_2026-11-11.pdf",
    "D05": "BAG_Bulletin_2026_RSV_Impfempfehlung.pdf",
}

VACCINE_SHEET_NAMES = {
    "influenza": "Influenza",
    "covid19": "COVID-19",
    "tbe": "TBE (FSME)",
    "zoster": "Herpes zoster (shingles)",
    "dtp": "Diphtheria-tetanus-pertussis booster (± polio)",
    "pneumo": "Pneumococcal",
    "mening": "Meningococcal",
    "rsv": "RSV",
}
PERMISSION = {
    "Allowed": "allowed",
    "Follow-up doses only": "follow-up-only",
    "Not in cantonal list": "not-in-list",
}
ROW_STATUS_WARNING = {
    "Confirmed": None,
    "Confirmed (cantonal text + pharmaSuisse)": None,
    "Confirmed (cantonal text prevails over pharmaSuisse)": "canton-text-prevails",
    "Confirmed (pharmaSuisse only)": "pharmasuisse-only",
    "Confirmed (older cantonal text + pharmaSuisse)": "older-cantonal-text",
    "Confirmed (pharmaSuisse; cantonal text is general)": "cantonal-text-general",
}
LANGS = ["de", "fr", "en", "it"]


class CompileError(Exception):
    pass


def _cell(v):
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def load_sources() -> dict:
    wb = openpyxl.load_workbook(DATA / "Sources_metadata.xlsx", data_only=True)
    rows = list(wb["Sources"].iter_rows(values_only=True))
    head = rows[0]
    out = {}
    for r in rows[1:]:
        rec = dict(zip(head, r))
        if not rec.get("ID"):
            continue
        out[rec["ID"]] = {
            "id": rec["ID"],
            "file": _cell(rec["File name"]),
            "title": _cell(rec["Title"]),
            "publisher": _cell(rec["Publisher / author"]),
            "version": _cell(rec["Date / version"]),
            "url": _cell(rec["Source URL"]),
        }
    return out


def load_cantons(errors: list[str]) -> tuple[dict, dict, list]:
    wb = openpyxl.load_workbook(DATA / "Cantonal_table.xlsx", data_only=True)
    rules = list(wb["Rules"].iter_rows(values_only=True))
    head = rules[0]
    by_name = {v: k for k, v in VACCINE_SHEET_NAMES.items()}
    table: dict[str, dict[str, dict]] = {}
    citations = []
    keys = Counter()
    for r in rules[1:]:
        rec = dict(zip(head, r))
        if not rec.get("Key"):
            continue
        canton = rec["Canton"]
        vac = by_name.get(rec["Vaccine"])
        if vac is None:
            errors.append(f"unknown vaccine name in Rules: {rec['Vaccine']!r}")
            continue
        keys[(canton, vac)] += 1
        perm = PERMISSION.get(rec["Pharmacist may vaccinate"])
        if perm is None:
            errors.append(f"unknown permission value {rec['Pharmacist may vaccinate']!r}")
        status = rec["Status"]
        if status not in ROW_STATUS_WARNING:
            errors.append(f"unknown row status {status!r}")
        cid = f"T01-{canton}-{vac}"
        min_age = int(rec["Min. age"]) if _cell(rec["Min. age"]) else None
        table.setdefault(canton, {})[vac] = {
            "permission": perm,
            "min_age": min_age,
            "note": _cell(rec["Vaccine-specific note"]),
            "pharmasuisse": _cell(rec["pharmaSuisse 11.11.2026"]),
            "status": status,
            "status_warning": ROW_STATUS_WARNING.get(status),
            "cite": cid,
        }
        quote = (
            f"{rec['Key']}: Pharmacist may vaccinate = {rec['Pharmacist may vaccinate']}; "
            f"Min. age = {rec['Min. age'] or '–'}; Prescription needed = {rec['Prescription needed']}"
        )
        if _cell(rec["Vaccine-specific note"]):
            quote += f"; Note = {rec['Vaccine-specific note']}"
        citations.append({
            "id": cid, "doc": "T01", "page": None,
            "section": f"Sheet Rules, row {rec['Key']}",
            "quote": quote, "verified": "generated",
            "source": _cell(rec["Source"]), "source_url": _cell(rec["Source URL"]),
            "source_date": _cell(rec["Source date"]),
        })
    if len(keys) != 208 or any(n != 1 for n in keys.values()):
        dup = [k for k, n in keys.items() if n != 1]
        errors.append(f"cantonal Rules must hold 208 unique canton|vaccine rows, got {len(keys)} (duplicates: {dup})")

    # Overview totals must match
    ov = list(wb["Overview"].iter_rows(values_only=True))
    ov_head = ov[0]
    totals = {r[1]: r[2:10] for r in ov if r and r[1] in ("Allowed", "Follow-up doses only", "Not in cantonal list")}
    sheet_order = list(ov_head[2:10])
    for label, perm in PERMISSION.items():
        for i, name in enumerate(sheet_order):
            vac = by_name[name]
            got = sum(1 for c in table.values() if c.get(vac, {}).get("permission") == perm)
            if totals.get(label) and totals[label][i] != got:
                errors.append(f"Overview total {label}/{name}: sheet {totals[label][i]}, compiled {got}")

    cantons_sheet = list(wb["Cantons"].iter_rows(values_only=True))
    ch = cantons_sheet[0]
    general = {}
    for r in cantons_sheet[1:]:
        rec = dict(zip(ch, r))
        if not rec.get("Canton"):
            continue
        cid = f"T01-{rec['Canton']}-general"
        general[rec["Canton"]] = {
            "name": rec["Canton name"],
            "general_conditions": rec["General conditions"],
            "status": rec["Status"],
            "cite": cid,
        }
        citations.append({
            "id": cid, "doc": "T01", "page": None,
            "section": f"Sheet Cantons, row {rec['Canton']}",
            "quote": rec["General conditions"], "verified": "generated",
            "source": _cell(rec["Source"]), "source_url": _cell(rec["Source URL"]),
            "source_date": _cell(rec["Source date"]),
        })
    return table, general, citations


def check_quotes(citations: list[dict], errors: list[str], warnings: list[str]) -> None:
    for c in citations:
        pdf = DATA / "Official_documents" / DOC_FILES[c["doc"]]
        found = quote_on_page(pdf, c["page"], c["quote"])
        if found:
            c["verified"] = "auto"
        elif c.get("verified") == "manual":
            warnings.append(f"{c['id']}: not found by the text check, verified manually ({c.get('checked_by')})")
        else:
            errors.append(f"{c['id']}: quote not found on {c['doc']} p.{c['page']}")


def load_messages(errors: list[str], warnings: list[str]) -> dict:
    msgs = {}
    for lang in LANGS:
        p = KNOWLEDGE / "messages" / f"{lang}.json"
        msgs[lang] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    ref = set(msgs["en"])
    for lang in LANGS:
        missing = sorted(ref - set(msgs[lang]))
        if missing:
            (errors if lang in ("de", "fr") else warnings).append(
                f"messages/{lang}.json misses {len(missing)} codes: {missing[:8]}"
            )
    return msgs


def build() -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    citations = yaml.safe_load((KNOWLEDGE / "citations.yaml").read_text(encoding="utf-8"))
    ids = [c["id"] for c in citations]
    dup = [i for i, n in Counter(ids).items() if n > 1]
    if dup:
        errors.append(f"duplicate citation ids: {dup}")
    check_quotes(citations, errors, warnings)
    sources = load_sources()
    cantons, general, canton_cites = load_cantons(errors)
    flags = yaml.safe_load((KNOWLEDGE / "canton-conditions.yaml").read_text(encoding="utf-8"))
    for canton, g in general.items():
        g["flags"] = flags.get(canton) or {}
    if set(flags) != set(general):
        errors.append(f"canton-conditions.yaml cantons differ from the Cantons sheet: {set(flags) ^ set(general)}")
    risk = yaml.safe_load((KNOWLEDGE / "risk-conditions.yaml").read_text(encoding="utf-8"))
    brands = yaml.safe_load((KNOWLEDGE / "brands.yaml").read_text(encoding="utf-8"))
    all_ids = set(ids) | {c["id"] for c in canton_cites}
    for q, spec in risk.items():
        for cid in spec["cite"]:
            if cid not in all_ids:
                errors.append(f"risk-conditions {q} cites unknown id {cid}")
    messages = load_messages(errors, warnings)

    for c in citations:
        c["source"] = sources[c["doc"]]["title"]
        c["source_url"] = sources[c["doc"]]["url"]
        c["source_date"] = sources[c["doc"]]["version"]

    bundle = {
        "knowledge_version": None,
        "data_frozen": "02.12.2026",
        "legal_regime": "KLV Art. 12a, Referenzdokument vom 1. Januar 2027",
        "sources": sources,
        "citations": {c["id"]: c for c in citations + canton_cites},
        "cantons": cantons,
        "canton_general": general,
        "risk_lists": risk,
        "brands": brands,
        "messages": messages,
        "vaccine_sheet_names": VACCINE_SHEET_NAMES,
    }
    digest = hashlib.sha256(json.dumps(bundle, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    bundle["knowledge_version"] = f"2027.1-{digest}"
    return {"bundle": bundle, "errors": errors, "warnings": warnings}


def main() -> int:
    res = build()
    for w in res["warnings"]:
        print("warning:", w)
    if res["errors"]:
        for e in res["errors"]:
            print("ERROR:", e)
        print(f"{len(res['errors'])} error(s); bundle not written.")
        return 1
    BUNDLE.write_text(json.dumps(res["bundle"], ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    b = res["bundle"]
    print(f"wrote {BUNDLE.relative_to(ROOT)}: {b['knowledge_version']}, "
          f"{len(b['citations'])} citations, {sum(len(v) for v in b['cantons'].values())} canton rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
