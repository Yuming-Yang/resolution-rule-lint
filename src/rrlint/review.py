"""Review worksheet for the draft evaluation labels (eval/REVIEW.md).

:func:`build_items` turns each label file into review items. An item holds the
draft value of every field under review, the question REVIEW.md asks about it,
what the extractor or linter makes of the same text, and excerpts of the filing
with their place in the CFTC document (file, page, section). Excerpts are found
by keyword cues per field; they help the reader find the clause and say
nothing about which value is right.

The worksheet never stores a conclusion of its own: every conclusion starts
empty and is filled in by the reviewer. :func:`compare` reads the reviewer's
export back and lists where it departs from the draft labels. Neither function
writes to the label files.
"""

from __future__ import annotations

import csv
import functools
import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path

from rrlint.corpus import read_jsonl
from rrlint.diff import diff_specs
from rrlint.evaluate import SCORED_FIELDS
from rrlint.extract import extract, rule_region
from rrlint.lint import lint_spec
from rrlint.schema import NOT_STATED, SOURCE_KINDS, Span
from rrlint.sections import split_sections

SECTIONS = ("gold", "disputes", "pairs", "false_alarms", "readme")
SECTION_TITLES = {
    "gold": "1. Test-split field labels",
    "disputes": "2. Dispute mechanism labels and texts",
    "pairs": "3. Real-pair labels",
    "false_alarms": "4. False-alarm judgements",
    "readme": "5. The five README differences",
}
LABEL_FILES = (
    "eval/gold/labels.jsonl",
    "eval/disputes/cases.jsonl",
    "eval/pairs/labels.jsonl",
    "eval/false-alarms/sample.jsonl",
    "README.md",
)

# Questions from eval/REVIEW.md, one per checklist row.
QUESTIONS = {
    "gold": "Read the terms and correct any field against eval/gold/GUIDELINES.md.",
    "disputes": "Check the labels list against docs/dispute-cases.md and the cited source; "
    "check that the quoted text is what the article prints; check the excluded reason.",
    "pairs": "Confirm same_underlying, then the six differs flags. The extracted fields are "
    "shown side by side, but decide from the text.",
    "false_alarms": "Mark the judgement as real, false_alarm or unclear.",
    "readme": "Read both filings for the claim.",
}

MECHANISMS = (
    "vague_predicate",
    "source_hierarchy",
    "trigger_basis",
    "time_boundary",
    "revision",
    "carve_out",
    "clarification",
    "oracle_governance",
    "operational_error",
    "source_manipulation",
)
PAIR_FIELDS = (
    "source_primary",
    "trigger_basis",
    "timezone",
    "comparator",
    "revisions",
    "carve_out",
)

# (kind, allowed values) per gold field; values follow eval/gold/GUIDELINES.md.
_STATED = ["stated", NOT_STATED]
GOLD_KINDS: dict[str, tuple[str, list[str]]] = {
    "source_primary": ("text", []),
    "source_kind": ("enum", list(SOURCE_KINDS)),
    "source_fallbacks": ("enum", _STATED),
    "source_order": ("enum", ["hierarchical", NOT_STATED]),
    "source_binding": ("enum", ["non_binding_instructions", NOT_STATED]),
    "window_inclusive": ("enum", _STATED),
    "timezone": ("list", ["ET", "CT", "MT", "PT", "UTC", "JST", "local"]),
    "unzoned_time": ("enum", ["yes", "no"]),
    "trigger_basis": (
        "list",
        ["occurs", "announced", "reported", "published_by_source", "confirmed", NOT_STATED],
    ),
    "comparator": ("list", [">", ">=", "<", "<=", "==", "between"]),
    "revisions": ("enum", ["first_release", "latest_before_expiration", "final", NOT_STATED]),
    "early_expiration": ("enum", ["yes", NOT_STATED]),
    "carve_out": (
        "list",
        ["death", "cancellation", "postponement", "last_traded_price", "void", NOT_STATED],
    ),
    "discretion": ("enum", _STATED),
    "vague_terms": ("list", []),
}

# Keyword cues per field, most specific first. Navigation only.
_SOURCE = r"Source Agenc\w*|Primary Sources?|Secondary Sources?|resolution source|according to"
_TIME = r"\b(?:ET|EST|EDT|CT|PT|UTC|GMT|JST)\b|Eastern|time zone|local time|\d{1,2}:\d{2}|<time>"
_VAGUE = r"Payout Criterion|Payout Condition|Official Product Name|Product Name"
CUES: dict[str, list[str]] = {
    "source_primary": [_SOURCE, r"published by|reported by|data provider"],
    "source_kind": [_SOURCE, r"announce|press release|credible report|official"],
    "source_fallbacks": [r"hierarch|Secondary Source|backup|substitut|unavailable", _SOURCE],
    "source_order": [r"hierarch|Primary Source|Secondary Source|prevail", _SOURCE],
    "source_binding": [r"convenience|non-binding|not part of the binding|informational"],
    "window_inclusive": [r"inclusive|exclusive|on or before|on or after|through", r"before|after"],
    "timezone": [_TIME],
    "unzoned_time": [r"<time>|\d{1,2}:\d{2}", _TIME],
    "trigger_basis": [r"announc|report|confirm|publish|certif|occur", _VAGUE],
    "comparator": [r"above|below|at least|at most|exactly|between|greater than|less than"],
    "revisions": [r"revis|correct|preliminary|first (?:release|publi)|Data Source Error"],
    "early_expiration": [r"sooner|earlier of|following the occurrence|early"],
    "carve_out": [r"death|dies|incapacit|cancel|postpon|last traded|fair (?:value|price)|void"],
    "discretion": [r"discretion|Market Outcome Review|Rule 7\.1|may adjust|review"],
    "vague_terms": [_VAGUE],
    "same_underlying": [r"Underlying|Official Product Name|Product Name"],
}
# Dispute mechanism and lint rule to the fields whose cues locate the clause.
CATEGORY_FIELDS = {
    "vague_predicate": ["vague_terms"],
    "source_hierarchy": ["source_primary", "source_fallbacks"],
    "trigger_basis": ["trigger_basis"],
    "time_boundary": ["timezone", "window_inclusive"],
    "revision": ["revisions"],
    "carve_out": ["carve_out"],
    "discretion": ["discretion"],
}
RULE_FIELDS = {
    "RR001": ["timezone", "unzoned_time"],
    "RR002": ["window_inclusive"],
    "RR003": ["trigger_basis"],
    "RR004": ["source_primary"],
    "RR005": ["source_fallbacks"],
    "RR006": ["revisions"],
    "RR007": ["vague_terms"],
    "RR008": ["comparator"],
    "RR009": ["discretion"],
    "RR010": ["carve_out"],
    "RR011": ["source_binding"],
    "RR012": ["vague_terms"],
    "RR013": ["trigger_basis"],
}
# Words in a README claim to the fields whose cues locate it.
CLAIM_CUES = {
    r"death|dies": ["carve_out"],
    r"source|record|reads|uses|settle on|put .* first": ["source_primary"],
    r"release|revision": ["revisions"],
    r"moment|window|average|\d:\d\d": ["timezone", "comparator"],
}

TextFor = Callable[[str], str | None]

EXCERPT_CHARS = 320
EXCERPTS_PER_FIELD = 4


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def label_hashes(root: Path) -> dict[str, str]:
    return {name: sha256_file(root / name) for name in LABEL_FILES if (root / name).exists()}


# ------------------------------------------------------------ locating text


def page_of(text: str, offset: int) -> int:
    """1-based page of an offset; ``pdf_text`` separates pages with a form feed."""
    return text.count("\f", 0, offset) + 1


@functools.cache
def _section_starts(text: str) -> list[tuple[int, str]]:
    """(offset of the label, label) for every section of the text."""
    return [(text.rfind(s.label, 0, s.start), s.label) for s in split_sections(text)]


def section_of(text: str, offset: int) -> str:
    """Label of the section an offset falls in (the label itself counts as inside)."""
    label = ""
    for start, name in _section_starts(text):
        if start > offset:
            break
        label = name
    return label


def locate(text: str, ref: str, start: int, end: int) -> dict:
    return {
        "doc": ref,
        "start": start,
        "end": end,
        "page": page_of(text, start),
        "section": section_of(text, start),
    }


def excerpt(text: str, ref: str, start: int, end: int) -> dict:
    """The sentence around ``text[start:end]``, capped at about EXCERPT_CHARS characters."""
    left = max(text.rfind(". ", 0, start) + 2, text.rfind("\n\n", 0, start) + 2, 0)
    left = max(left, start - EXCERPT_CHARS // 2)
    right_stop = text.find(". ", end)
    right = len(text) if right_stop == -1 else right_stop + 1
    right = min(right, end + EXCERPT_CHARS // 2)
    return {
        **locate(text, ref, start, end),
        "text": text[left:right].replace("\f", " "),
        "mark": [start - left, end - left],
    }


def cue_excerpts(text: str, ref: str, field: str, limit: int = EXCERPTS_PER_FIELD) -> list[dict]:
    start, end = rule_region(text)
    out: list[dict] = []
    covered: list[tuple[int, int]] = []
    for cue in CUES.get(field, []):
        for m in re.finditer(cue, text[start:end], re.IGNORECASE):
            a, b = start + m.start(), start + m.end()
            if any(lo <= a < hi for lo, hi in covered):
                continue
            ex = excerpt(text, ref, a, b)
            covered.append((a - ex["mark"][0], a - ex["mark"][0] + len(ex["text"])))
            out.append(ex)
            if len(out) >= limit:
                return out
    return out


def _span_excerpt(text: str, ref: str, span: Span | None) -> dict | None:
    return excerpt(text, ref, span.start, span.end) if span else None


# ------------------------------------------------------------ engine output


def engine_fields(text: str, ref: str, venue: str | None, names: tuple[str, ...]) -> dict:
    spec = extract(text, venue)
    out = {}
    for name in names:
        f = spec.get(name)
        out[name] = (
            {"value": None, "pattern": "", "where": None}
            if f is None
            else {
                "value": f.value,
                "pattern": f.pattern,
                "where": _span_excerpt(text, ref, f.span),
            }
        )
    return out


def engine_findings(text: str, ref: str | None, venue: str | None = None) -> list[dict]:
    spec = extract(text, venue)
    out = []
    for f in lint_spec(spec, text):
        out.append(
            {
                "rule": f.rule,
                "severity": f.severity,
                "category": f.category,
                "message": f.message,
                "where": _span_excerpt(text, ref, f.span) if ref else None,
            }
        )
    return out


# ------------------------------------------------------------ items per section


def _field(name: str, draft, kind: str, options: list[str], **extra) -> dict:
    return {"name": name, "draft": draft, "kind": kind, "options": options, **extra}


def parse_guidelines(path: Path) -> dict[str, str]:
    out = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        m = re.match(r"\| `(\w+)` \| (.+?) \| (.+) \|$", line)
        if m:
            out[m.group(1)] = f"Values: {m.group(2)}. {m.group(3)}"
    return out


def parse_dispute_rows(path: Path) -> dict[str, str]:
    """Row of docs/dispute-cases.md per case number."""
    out = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        m = re.match(r"\| (\d+) \| (.+) \|$", line)
        if m:
            out[m.group(1)] = " | ".join(c.strip() for c in m.group(2).split(" | "))
    return out


def parse_readme_claims(path: Path) -> list[dict]:
    text = path.read_text()
    m = re.search(r"### Five differences between the venues\n(.*?)\n## ", text, re.S)
    if not m:
        return []
    claims = []
    for item in re.finditer(r"^(\d+)\. \*\*(.+?)\*\* (.+)$", m.group(1), re.M):
        refs = []
        for org, ids in re.findall(r"\((KEX|QCEX) ([\d, ]+)\)", item.group(3)):
            refs += [f"{org}:{i}" for i in re.findall(r"\d+", ids)]
        claims.append(
            {"n": item.group(1), "heading": item.group(2), "claim": item.group(3), "refs": refs}
        )
    return claims


def gold_items(root: Path, text_for: TextFor) -> list[dict]:
    guide = parse_guidelines(root / "eval/gold/GUIDELINES.md")
    titles = {
        (r["org"], r["filing_id"]): r["title"]
        for r in read_jsonl(root / "eval/gold/selection.jsonl")
    }
    items = []
    for row in read_jsonl(root / "eval/gold/labels.jsonl"):
        if row["split"] != "test":
            continue
        ref = f"{row['org']}:{row['filing_id']}"
        text = text_for(ref)
        engine = engine_fields(text, ref, row["org"], SCORED_FIELDS) if text else {}
        fields = []
        for name in SCORED_FIELDS:
            kind, options = GOLD_KINDS[name]
            fields.append(
                _field(
                    name,
                    row[name],
                    kind,
                    options,
                    guideline=guide.get(name, ""),
                    engine=engine.get(name),
                    excerpts=cue_excerpts(text, ref, name) if text else [],
                )
            )
        items.append(
            {
                "id": f"gold:{ref}",
                "section": "gold",
                "title": titles.get((row["org"], row["filing_id"]), ref),
                "documents": [ref],
                "context": {},
                "engine": None,
                "fields": fields,
            }
        )
    return items


def dispute_items(root: Path, text_for: TextFor) -> list[dict]:
    rows = parse_dispute_rows(root / "docs/dispute-cases.md")
    items = []
    for case in read_jsonl(root / "eval/disputes/cases.jsonl"):
        number = re.match(r"\d+", case["case"]).group(0)
        kind = case["text_kind"]
        ref = case["ref"]
        text = text_for(ref) if ref else case["text"]
        findings = engine_findings(text, ref) if text else None
        excerpts = []
        if ref and text:
            for label in case["labels"]:
                for name in CATEGORY_FIELDS.get(label, []):
                    excerpts += cue_excerpts(text, ref, name, limit=2)
        fields = []
        if kind == "unavailable":
            fields.append(_field("excluded_reason", case["note"], "text", []))
        else:
            fields.append(
                _field("labels", case["labels"], "list", list(MECHANISMS), excerpts=excerpts)
            )
            if kind == "filing":
                first = cue_excerpts(text, ref, "vague_terms", limit=1) if text else []
                fields.append(_field("ref", ref, "text", [], excerpts=first))
            else:
                fields.append(_field("text", case["text"], "text", []))
        engine = None
        if findings is not None:
            engine = {
                "fired_categories": sorted(
                    {f["category"] for f in findings if f["severity"] in ("error", "warn")}
                ),
                "findings": findings,
            }
        items.append(
            {
                "id": f"dispute:{case['case']}",
                "section": "disputes",
                "title": rows.get(number, "").split(" | ")[1] if number in rows else "",
                "documents": [ref] if ref else [],
                "context": {
                    "venue": case["venue"],
                    "text_kind": kind,
                    "in_scope": case["in_scope"],
                    "source": case["source"],
                    "draft_note": case["note"],
                    "docs/dispute-cases.md": rows.get(number, ""),
                },
                "engine": engine,
                "fields": fields,
            }
        )
    return items


def pair_items(root: Path, text_for: TextFor) -> list[dict]:
    titles = {}
    for c in read_jsonl(root / "eval/pairs/candidates.jsonl"):
        titles[(c["pmus"], c["kalshi"])] = (c["topic"], c["pmus_title"], c["kalshi_title"])
    items = []
    for row in read_jsonl(root / "eval/pairs/labels.jsonl"):
        a, b = f"QCEX:{row['pmus']}", f"KEX:{row['kalshi']}"
        ta, tb = text_for(a), text_for(b)
        engine = None
        names = ("question", "underlying", *PAIR_FIELDS)
        if ta and tb:
            result = diff_specs(extract(ta, "QCEX"), extract(tb, "KEX"), ta, tb)
            engine = {
                "verdict": result.verdict,
                "differences": [d.field for d in result.differences],
                "undetermined": result.undetermined,
                "fields": {
                    a: engine_fields(ta, a, "QCEX", names),
                    b: engine_fields(tb, b, "KEX", names),
                },
            }

        def ex(name: str, docs=((a, ta), (b, tb))) -> list[dict]:
            return [e for ref, t in docs if t for e in cue_excerpts(t, ref, name, limit=2)]

        differs = row.get("differs") or {}
        fields = [
            _field(
                "same_underlying",
                row["same_underlying"],
                "bool",
                [],
                excerpts=ex("same_underlying"),
            )
        ]
        for name in PAIR_FIELDS:
            fields.append(
                _field(f"differs.{name}", differs.get(name), "bool", [], excerpts=ex(name))
            )
        topic, pt, kt = titles.get((row["pmus"], row["kalshi"]), ("", "", ""))
        items.append(
            {
                "id": f"pair:{row['pmus']}-{row['kalshi']}",
                "section": "pairs",
                "title": f"{topic}: {pt} / {kt}".strip(": /"),
                "documents": [a, b],
                "context": {"draft_note": row.get("note", "")},
                "engine": engine,
                "fields": fields,
            }
        )
    return items


def false_alarm_items(root: Path, text_for: TextFor) -> list[dict]:
    items = []
    for row in read_jsonl(root / "eval/false-alarms/sample.jsonl"):
        ref = row["filing"]
        text = text_for(ref)
        excerpts = []
        engine = None
        if text:
            evidence = row["evidence"]
            if evidence:
                flat = re.sub(r"\s", " ", text)
                pattern = r"\s+".join(re.escape(w) for w in evidence.split())
                for m in list(re.finditer(pattern, flat))[:2]:
                    excerpts.append(excerpt(text, ref, m.start(), m.end()))
            for name in RULE_FIELDS.get(row["rule"], []):
                excerpts += cue_excerpts(text, ref, name, limit=3)
            org = ref.split(":")[0]
            findings = [f for f in engine_findings(text, ref, None) if f["rule"] == row["rule"]]
            used = RULE_FIELDS.get(row["rule"], [])
            engine = {
                "findings": findings,
                "fields": engine_fields(text, ref, org, tuple(used)) if used else {},
            }
        items.append(
            {
                "id": f"fa:{ref}:{row['rule']}",
                "section": "false_alarms",
                "title": f"{row['rule']} ({row['severity']}): {row['message']}",
                "documents": [ref],
                "context": {"evidence": row["evidence"], "draft_note": row["note"]},
                "engine": engine,
                "fields": [
                    _field(
                        "judgement",
                        row["judgement"],
                        "enum",
                        ["real", "false_alarm", "unclear"],
                        excerpts=excerpts,
                    )
                ],
            }
        )
    return items


def readme_items(root: Path, text_for: TextFor) -> list[dict]:
    items = []
    for claim in parse_readme_claims(root / "README.md"):
        texts = {r: text_for(r) for r in claim["refs"]}
        names: list[str] = []
        for pattern, fields in CLAIM_CUES.items():
            if re.search(pattern, claim["claim"], re.I):
                names += [f for f in fields if f not in names]
        excerpts = []
        for ref, t in texts.items():
            if t:
                for name in names:
                    excerpts += cue_excerpts(t, ref, name, limit=2)
        qcex = [r for r in claim["refs"] if r.startswith("QCEX")]
        kex = [r for r in claim["refs"] if r.startswith("KEX")]
        diffs = []
        for a, b in zip(qcex, kex, strict=False):
            if texts.get(a) and texts.get(b):
                r = diff_specs(extract(texts[a], "QCEX"), extract(texts[b], "KEX"))
                diffs.append(
                    {
                        "pair": f"{a} vs {b}",
                        "verdict": r.verdict,
                        "differences": [
                            {"field": d.field, "a": d.a, "b": d.b} for d in r.differences
                        ],
                    }
                )
        items.append(
            {
                "id": f"readme:{claim['n']}",
                "section": "readme",
                "title": claim["heading"],
                "documents": claim["refs"],
                "context": {},
                "engine": {"diffs": diffs} if diffs else None,
                "fields": [_field("claim", claim["claim"], "text", [], excerpts=excerpts)],
            }
        )
    return items


BUILDERS = {
    "gold": gold_items,
    "disputes": dispute_items,
    "pairs": pair_items,
    "false_alarms": false_alarm_items,
    "readme": readme_items,
}


def build_items(root: Path, text_for: TextFor = lambda ref: None) -> list[dict]:
    """Every review item, in REVIEW.md order. ``text_for`` returns a filing's text or None."""
    items = []
    for section in SECTIONS:
        items += BUILDERS[section](root, text_for)
    return items


# ------------------------------------------------------------ the HTML page

TEMPLATE = Path(__file__).with_name("review_sheet.html")
FORMAT = "rrlint-review/1"


def payload(items: list[dict], docs: dict[str, dict], hashes: dict[str, str], hide_engine) -> dict:
    """Everything the page needs. ``docs`` maps ORG:ID to file, url, sha256 and text (or None)."""
    used = {r for it in items for r in it["documents"]}
    key = hashlib.sha256(
        "".join(f"{k}={v};" for k, v in sorted(hashes.items())).encode()
    ).hexdigest()[:16]
    return {
        "meta": {
            "format": FORMAT,
            "key": key,
            "label_sha256": hashes,
            "hide_engine": sorted(hide_engine),
        },
        "sections": [
            {"id": s, "title": SECTION_TITLES[s], "question": QUESTIONS[s]} for s in SECTIONS
        ],
        "items": items,
        "docs": {
            ref: {
                **docs[ref],
                "pages": page_of(docs[ref]["text"], len(docs[ref]["text"]))
                if docs[ref].get("text")
                else None,
            }
            for ref in sorted(used)
            if ref in docs
        },
    }


def render_html(data: dict) -> str:
    """One self-contained page: no external scripts, styles or fonts."""
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    blob = blob.replace("</", "<\\/").replace("<!--", "<\\!--")
    return TEMPLATE.read_text().replace("__DATA__", blob)


# ------------------------------------------------------------ reading an export back


def read_export(path: Path) -> dict:
    """An export from the page, as JSON or CSV, in the JSON shape."""
    if path.suffix.lower() == ".csv":
        conclusions, notes, meta = [], [], {}
        with path.open(newline="") as fh:
            for row in csv.DictReader(fh):
                if row["item"].startswith("#"):
                    meta[row["item"][1:]] = row["value"]
                elif not row["field"]:
                    notes.append({"item": row["item"], "note": row["note"]})
                else:
                    conclusions.append(row)
        hashes = json.loads(meta["label_sha256"]) if meta.get("label_sha256") else {}
        return {
            "format": FORMAT,
            "reviewer": meta.get("reviewer", ""),
            "worksheet": {"label_sha256": hashes},
            "conclusions": conclusions,
            "item_notes": notes,
        }
    data = json.loads(path.read_text())
    if data.get("format") != FORMAT:
        raise ValueError(f"{path} is not a worksheet export ({FORMAT})")
    return data


def _coerce(kind: str, value):
    """A value from a CSV cell (always a string) or from JSON, in the field's type."""
    if not isinstance(value, str):
        return value
    if value == "":
        return None
    if kind in ("list", "bool"):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            if kind == "list":
                return [v.strip() for v in value.split(",") if v.strip()]
    return value


def _norm_value(kind: str, value):
    if kind == "list":
        if value is None:
            return None
        values = value if isinstance(value, list) else [value]
        return sorted(str(v) for v in values)
    if kind == "text" and isinstance(value, str):
        return " ".join(value.split())
    return value


def compare(export: dict, items: list[dict], hashes_now: dict[str, str]) -> dict:
    """Where the reviewer's conclusions depart from the draft labels as they are now."""
    fields = {(it["id"], f["name"]): (it, f) for it in items for f in it["fields"]}
    got: dict[tuple[str, str], dict] = {}
    warnings = []
    for row in export.get("conclusions", []):
        key = (row["item"], row["field"])
        if key not in fields:
            if row.get("status"):
                warnings.append(f"{row['item']} {row['field']}: not in the current label files")
            continue
        got[key] = row
    then = export.get("worksheet", {}).get("label_sha256", {})
    stale = sorted(k for k in set(then) | set(hashes_now) if then.get(k) != hashes_now.get(k))

    counts = {
        s: dict.fromkeys(("items", "fields", "confirmed", "corrected", "unclear", "open"), 0)
        for s in SECTIONS
    }
    changes, unclear, notes, open_items, seen_first = [], [], [], {}, 0
    for it in items:
        c = counts[it["section"]]
        c["items"] += 1
        for f in it["fields"]:
            c["fields"] += 1
            row = got.get((it["id"], f["name"]), {})
            status = row.get("status") or ""
            note = row.get("note") or ""
            if row.get("engine_seen_first") in (True, "true", "True"):
                seen_first += 1
            if status not in ("", "confirmed", "corrected", "unclear"):
                warnings.append(f"{it['id']} {f['name']}: unknown status {status!r}")
                status = ""
            if not status:
                c["open"] += 1
                open_items[it["id"]] = open_items.get(it["id"], 0) + 1
                continue
            c[status] += 1
            entry = {"item": it["id"], "field": f["name"], "draft": f["draft"], "note": note}
            if status == "corrected":
                value = _coerce(f["kind"], row.get("value"))
                if value is None:
                    warnings.append(f"{it['id']} {f['name']}: marked corrected with no value")
                elif _norm_value(f["kind"], value) == _norm_value(f["kind"], f["draft"]):
                    warnings.append(
                        f"{it['id']} {f['name']}: marked corrected but the value equals the draft"
                    )
                changes.append({**entry, "reviewed": value})
            elif status == "unclear":
                unclear.append(entry)
            elif note:
                notes.append(entry)
    item_notes = [n for n in export.get("item_notes", []) if n.get("note")]
    return {
        "reviewer": export.get("reviewer", ""),
        "stale_files": stale,
        "sections": counts,
        "changes": changes,
        "unclear": unclear,
        "notes_on_confirmed": notes,
        "item_notes": item_notes,
        "open_items": open_items,
        "engine_seen_first": seen_first,
        "warnings": warnings,
    }


def _cell(v) -> str:
    if v is None:
        s = "—"
    elif isinstance(v, str):
        s = v
    else:
        s = json.dumps(v, ensure_ascii=False)
    return s.replace("|", "\\|").replace("\n", " ")


def report_markdown(report: dict) -> str:
    lines = [
        "# Label review: differences from the draft labels",
        "",
        f"Reviewer: {report['reviewer'] or '(not given)'}. "
        "This report lists the reviewer's conclusions; it does not change any label file.",
        "",
    ]
    if report["stale_files"]:
        lines += [
            "**The label files changed after the worksheet was built:** "
            + ", ".join(f"`{f}`" for f in report["stale_files"])
            + ". Drafts below are the current ones; rebuild the worksheet before reviewing more.",
            "",
        ]
    lines += [
        "| Section | Items | Fields | Confirmed | Corrected | Unclear | Not reviewed |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for s in SECTIONS:
        c = report["sections"][s]
        lines.append(
            f"| {SECTION_TITLES[s]} | {c['items']} | {c['fields']} | {c['confirmed']} | "
            f"{c['corrected']} | {c['unclear']} | {c['open']} |"
        )
    if report["engine_seen_first"]:
        lines += [
            "",
            f"Extractor output was opened before the conclusion on "
            f"{report['engine_seen_first']} field(s).",
        ]

    def table(title: str, rows: list[dict], with_value: bool) -> None:
        nonlocal lines
        lines += ["", f"## {title} ({len(rows)})", ""]
        if not rows:
            lines.append("None.")
            return
        head = "| Item | Field | Draft |" + (" Reviewed |" if with_value else "") + " Note |"
        lines += [head, "|" + " --- |" * (head.count("|") - 1)]
        for r in rows:
            mid = f" {_cell(r['reviewed'])} |" if with_value else ""
            item = f"| `{r['item']}` | `{r['field']}` | {_cell(r['draft'])} |"
            lines.append(f"{item}{mid} {_cell(r['note'])} |")

    table("Corrected", report["changes"], True)
    table("Unclear", report["unclear"], False)
    table("Notes on confirmed fields", report["notes_on_confirmed"], False)
    lines += ["", f"## Item notes ({len(report['item_notes'])})", ""]
    lines += [f"- `{n['item']}`: {_cell(n['note'])}" for n in report["item_notes"]] or ["None."]
    lines += ["", f"## Not fully reviewed ({len(report['open_items'])} items)", ""]
    lines += [f"- `{item}`: {n} field(s) open" for item, n in report["open_items"].items()] or [
        "None."
    ]
    if report["warnings"]:
        lines += ["", "## Warnings", ""] + [f"- {w}" for w in report["warnings"]]
    return "\n".join(lines) + "\n"
