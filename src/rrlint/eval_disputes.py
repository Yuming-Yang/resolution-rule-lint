"""Dispute recall (SPEC, Evaluation 2).

Each case in eval/disputes/cases.jsonl has mechanism labels assigned before
the linter was run on it, and a rule text: a CFTC filing in force before the
dispute, or (for polymarket.com) the rule wording quoted in news coverage
(DECISIONS.md, D3). A case counts as recalled when the linter emits at least
one warning or error in one of the case's in-scope categories.

Caveat built into the data: several vague terms in the linter's list were
chosen from these same disputes, so recall on vague-predicate cases is
partly by construction. The result is also reported without them.
"""

from __future__ import annotations

from collections.abc import Callable

from rrlint.lint import lint


def evaluate(cases: list[dict], text_for: Callable[[dict], str | None]) -> dict:
    rows = []
    for case in cases:
        if case["text_kind"] == "unavailable" or not case["in_scope"]:
            continue
        text = text_for(case)
        if text is None:
            continue
        _, findings = lint(text)
        fired = sorted({f.category for f in findings if f.severity in ("error", "warn")})
        rules = sorted({f.rule for f in findings if f.severity in ("error", "warn")})
        hit = sorted(set(fired) & set(case["in_scope"]))
        rows.append(
            {
                "case": case["case"],
                "venue": case["venue"],
                "text_kind": case["text_kind"],
                "labels": case["in_scope"],
                "fired_categories": fired,
                "rules": rules,
                "recalled": bool(hit),
                "matched": hit,
            }
        )

    def share(subset: list[dict]) -> dict:
        n = len(subset)
        k = sum(r["recalled"] for r in subset)
        return {"recalled": k, "cases": n, "recall": round(k / n, 3) if n else None}

    not_only_vague = [r for r in rows if set(r["labels"]) - {"vague_predicate"}]
    mechanism_hits = {}
    for label in sorted({lab for r in rows for lab in r["labels"]}):
        with_label = [r for r in rows if label in r["labels"]]
        mechanism_hits[label] = {
            "cases": len(with_label),
            "flagged": sum(label in r["fired_categories"] for r in with_label),
        }
    return {
        "overall": share(rows),
        "excluding_vague_only_cases": share(
            [
                {**r, "recalled": bool(set(r["matched"]) - {"vague_predicate"})}
                for r in not_only_vague
            ]
        ),
        "by_text_kind": {
            k: share([r for r in rows if r["text_kind"] == k])
            for k in sorted({r["text_kind"] for r in rows})
        },
        "by_mechanism": mechanism_hits,
        "excluded": [c["case"] for c in cases if c["text_kind"] == "unavailable"],
        "cases": rows,
    }
