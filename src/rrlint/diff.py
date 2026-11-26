"""Compare two resolution rules field by field (SPEC, Cross-contract comparison).

Verdicts:

- ``equivalent``: every resolution-relevant field matches after normalization,
  and the texts are the same apart from whitespace.
- ``worded_differently``: the fields match but the wording differs.
- ``materially_different``: at least one field differs in a way that can change
  the outcome; each such field comes with a splitting scenario.
- ``undetermined``: a resolution-relevant field could not be extracted on one
  side, or a core field (the source, the trigger) is not stated on either.
  Two rules that are both silent on what decides them are not the same rule.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from rrlint.extract import extract, rule_region
from rrlint.schema import NOT_STATED, RuleSpec

# Fields that can change the outcome, in the order differences are reported.
MATERIAL_FIELDS = (
    "source_primary",
    "trigger_basis",
    "timezone",
    "unzoned_time",
    "window_inclusive",
    "comparator",
    "revisions",
    "carve_out",
    "source_order",
    "vague_terms",
)

# Without these, two rules cannot be called the same however the rest compares.
CORE_FIELDS = ("source_primary", "trigger_basis")

_STOP = {"the", "of", "and", "or", "official", "u.s.", "united", "states", "a", "an", "inc", "ltd"}


def _tokens(s: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", s.lower()) if t not in _STOP}


def same_source(a: str, b: str) -> bool:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return a == b
    return len(ta & tb) / min(len(ta), len(tb)) >= 0.6


def _same(name: str, a, b) -> bool:
    if name == "source_primary" and NOT_STATED not in (a, b):
        return same_source(str(a), str(b))
    if isinstance(a, list) or isinstance(b, list):
        return sorted(a if isinstance(a, list) else [a]) == sorted(
            b if isinstance(b, list) else [b]
        )
    return a == b


def _show(v) -> str:
    if v == NOT_STATED:
        return "not stated"
    if isinstance(v, list):
        return ", ".join(v) if v else "none"
    return str(v)


SCENARIOS = {
    "source_primary": "The two named sources publish different figures, or one publishes and the "
    "other does not, by the deadline: each contract settles on its own source.",
    "trigger_basis": "The event happens before the deadline but is announced or confirmed only "
    "after it (or the reverse): one contract counts the event, the other does not.",
    "timezone": "The event happens late in the evening of the deadline day: inside the window in "
    "one time zone, after it in the other.",
    "unzoned_time": "An event near a clock-time cut-off: the contract that gives no time zone can "
    "be read either way.",
    "window_inclusive": "The event happens exactly on the boundary date: one rule says whether the "
    "boundary counts, the other is silent.",
    "comparator": "The value lands exactly on the threshold: 'above' pays No, 'at least' pays Yes.",
    "revisions": "The source revises its first figure across the threshold before expiration: one "
    "contract keeps the first figure, the other uses the revision.",
    "carve_out": "A named contingency happens (a death, a cancellation, a postponement): one "
    "contract settles on a special rule such as the last traded price, the other as written.",
    "source_order": "The named sources disagree: one rule says which prevails, the other leaves it "
    "to the venue.",
    "vague_terms": "Something happens that arguably fits an undefined word in one rule: that "
    "contract becomes a judgement call while the other does not.",
}


@dataclass
class Difference:
    field: str
    a: object
    b: object
    scenario: str


@dataclass
class DiffResult:
    verdict: str
    differences: list[Difference] = field(default_factory=list)
    undetermined: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def diff_specs(a: RuleSpec, b: RuleSpec, text_a: str = "", text_b: str = "") -> DiffResult:
    result = DiffResult(verdict="equivalent")
    for name in MATERIAL_FIELDS:
        fa, fb = a.get(name), b.get(name)
        if fa is None or fb is None:
            result.undetermined.append(name)
            continue
        if name in CORE_FIELDS and fa.value == fb.value == NOT_STATED:
            result.undetermined.append(name)
            continue
        if not _same(name, fa.value, fb.value):
            result.differences.append(
                Difference(name, _show(fa.value), _show(fb.value), SCENARIOS[name])
            )
    if result.differences:
        result.verdict = "materially_different"
    elif result.undetermined:
        result.verdict = "undetermined"
    else:
        wa = " ".join(text_a[slice(*rule_region(text_a))].split()) if text_a else ""
        wb = " ".join(text_b[slice(*rule_region(text_b))].split()) if text_b else ""
        result.verdict = "equivalent" if wa == wb else "worded_differently"
    return result


def diff(text_a: str, text_b: str) -> DiffResult:
    return diff_specs(extract(text_a), extract(text_b), text_a, text_b)
