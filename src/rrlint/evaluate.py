"""Score extraction against the gold labels (SPEC, Evaluation 1)."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

from rrlint.corpus import cached_text, read_jsonl
from rrlint.extract import extract
from rrlint.http import Fetcher
from rrlint.schema import NOT_STATED

SCORED_FIELDS = (
    "source_primary",
    "source_kind",
    "source_fallbacks",
    "source_order",
    "source_binding",
    "window_inclusive",
    "timezone",
    "unzoned_time",
    "trigger_basis",
    "comparator",
    "revisions",
    "early_expiration",
    "carve_out",
    "discretion",
    "vague_terms",
)
_STOP = {
    "the",
    "of",
    "and",
    "or",
    "for",
    "by",
    "in",
    "to",
    "official",
    "u.s.",
    "us",
    "united",
    "states",
    "&",
    "a",
    "an",
    "inc.",
}


def _tokens(s: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9.<>{}]+", s.lower()) if t not in _STOP}


def match(field: str, gold: object, predicted: object) -> bool:
    """Whether a predicted value counts as correct for a gold label."""
    if field == "source_primary":
        if gold == NOT_STATED or predicted in (None, NOT_STATED):
            return gold == predicted
        g, p = _tokens(str(gold)), _tokens(str(predicted))
        if not g or not p:
            return False
        # Most of the gold name is found, without a much longer prediction.
        return len(g & p) / len(g) >= 0.6 and len(g & p) / len(p) >= 0.3
    if isinstance(gold, list) or isinstance(predicted, list):
        g = gold if isinstance(gold, list) else [gold]
        p = predicted if isinstance(predicted, list) else [predicted]
        return sorted(g) == sorted(p)
    return gold == predicted


def evaluate(
    labels_path: Path, data: Path, cache: Path, split: str, reviewed_only: bool = False
) -> dict:
    """Score extraction against the gold labels of one split.

    With ``reviewed_only``, only rows carrying a ``review`` record count, and any
    field the review left ``unclear`` is not scored.
    """
    fetcher = Fetcher(cache)
    urls = {
        (d["org"], d["filing_id"]): d["url"]
        for d in read_jsonl(data / "documents.jsonl")
        if d["role"] == "terms"
    }
    per_field: dict[str, list[bool]] = defaultdict(list)
    errors = []
    labels = [r for r in read_jsonl(labels_path) if r["split"] == split]
    if reviewed_only:
        labels = [r for r in labels if r.get("review")]
    unscored = 0
    for gold in labels:
        text = cached_text(fetcher, urls[(gold["org"], gold["filing_id"])])
        spec = extract(text, venue=gold["org"])
        skip = set(gold["review"].get("unclear", [])) if reviewed_only else set()
        unscored += len(skip)
        for field in SCORED_FIELDS:
            if field in skip:
                continue
            f = spec.get(field)
            predicted = f.value if f is not None else None
            ok = match(field, gold[field], predicted)
            per_field[field].append(ok)
            if not ok:
                errors.append(
                    {
                        "org": gold["org"],
                        "filing_id": gold["filing_id"],
                        "field": field,
                        "gold": gold[field],
                        "predicted": predicted,
                    }
                )
    fields = {
        f: {"correct": sum(v), "n": len(v), "accuracy": round(sum(v) / len(v), 3)}
        for f, v in per_field.items()
    }
    total = sum(sum(v) for v in per_field.values())
    count = sum(len(v) for v in per_field.values())
    return {
        "split": split,
        "filings": len(labels),
        "reviewed_only": reviewed_only,
        "unclear_fields_not_scored": unscored,
        "overall_accuracy": round(total / count, 3) if count else None,
        "fields": fields,
        "errors": errors,
    }


def markdown(result: dict, pending_review: bool) -> str:
    if result.get("reviewed_only"):
        note = " with reviewed labels"
        skipped = result.get("unclear_fields_not_scored", 0)
        if skipped:
            note += f"; {skipped} field(s) left unclear by the review are not scored"
    else:
        note = " (draft labels, pending review)" if pending_review else ""
    lines = [
        f"Split `{result['split']}`, {result['filings']} filings{note}. "
        f"Overall field accuracy {result['overall_accuracy']:.1%}.",
        "",
        "| Field | Correct | Accuracy |",
        "| --- | --- | --- |",
    ]
    for field, r in result["fields"].items():
        lines.append(f"| `{field}` | {r['correct']}/{r['n']} | {r['accuracy']:.0%} |")
    return "\n".join(lines)


def write(result: dict, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
