"""False-alarm evaluation for the linter (SPEC, Evaluation 3).

Runs the linter on filings with no known dispute and reports how many findings
each gets, by rule and severity. A linter that flags everything would reach full
recall on the dispute set, so this number has to sit next to recall.

It also draws a fixed sample of warning and error findings for a person to judge
(is the flagged gap real?). Those judgements are the precision estimate.
"""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from collections.abc import Iterable

from rrlint.lint import lint


def stats(texts: dict[str, str]) -> tuple[dict, list[dict]]:
    by_rule: dict[str, Counter] = defaultdict(Counter)
    per_filing = []
    findings_out = []
    for key, text in texts.items():
        _, findings = lint(text)
        per_filing.append(sum(f.severity in ("error", "warn") for f in findings))
        for f in findings:
            by_rule[f.rule][f.severity] += 1
            if f.severity in ("error", "warn"):
                snippet = ""
                if f.span:
                    snippet = " ".join(text[f.span.start : f.span.end].split())[:120]
                findings_out.append(
                    {
                        "filing": key,
                        "rule": f.rule,
                        "severity": f.severity,
                        "message": f.message,
                        "evidence": snippet,
                    }
                )
    n = len(texts)
    summary = {
        "filings": n,
        "warn_or_error_per_filing": round(sum(per_filing) / n, 2) if n else None,
        "filings_with_no_warning": sum(c == 0 for c in per_filing),
        "rules": {
            rule: {
                "filings_flagged_share": round(sum(c.values()) / n, 3) if n else None,
                **dict(c),
            }
            for rule, c in sorted(by_rule.items())
        },
    }
    return summary, findings_out


def precision_sample(findings: list[dict], size: int = 50, seed: int = 0) -> list[dict]:
    """A fixed sample of warning/error findings, at most a third from any one rule."""
    ranked = sorted(
        findings,
        key=lambda f: hashlib.sha256(
            f"{seed}:{f['filing']}:{f['rule']}:{f['message']}".encode()
        ).hexdigest(),
    )
    cap = max(1, size // 3)
    taken: Counter = Counter()
    out = []
    for f in ranked:
        if len(out) >= size:
            break
        if taken[f["rule"]] < cap:
            out.append(f)
            taken[f["rule"]] += 1
    return out


JUDGEMENTS = ("real", "false_alarm", "unclear")


def judgement_summary(rows: Iterable[dict]) -> dict:
    """Tally the judgements in the precision sample.

    Precision is the share of judged findings that are real gaps; findings judged
    ``unclear`` are left out of both numerator and denominator.
    """
    rows = list(rows)
    counts = Counter(r.get("judgement") or "unjudged" for r in rows)
    real, false_alarm = counts["real"], counts["false_alarm"]
    decided = real + false_alarm
    return {
        "findings": len(rows),
        **{j: counts[j] for j in JUDGEMENTS},
        "unjudged": counts["unjudged"],
        "other": sum(n for j, n in counts.items() if j not in (*JUDGEMENTS, "unjudged")),
        "judged_by": sorted({r.get("judged_by") or "" for r in rows} - {""}),
        "precision": round(real / decided, 3) if decided else None,
        "precision_numerator": real,
        "precision_denominator": decided,
    }


def format_judgements(summary: dict, source: str) -> list[str]:
    who = ", ".join(summary["judged_by"]) or "no judge recorded"
    counts = ", ".join(f"{j} {summary[j]}" for j in JUDGEMENTS)
    for extra in ("unjudged", "other"):
        if summary[extra]:
            counts += f", {extra} {summary[extra]}"
    lines = [f"judgements in {source} ({summary['findings']} findings; {who}): {counts}"]
    if summary["precision"] is None:
        lines.append("precision excluding unclear: no finding judged real or false_alarm")
    else:
        n, d = summary["precision_numerator"], summary["precision_denominator"]
        lines.append(f"precision excluding unclear: {n}/{d} = {n / d:.1%}")
    return lines
