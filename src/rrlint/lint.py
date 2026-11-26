"""The lint catalog (SPEC, Lint rules): checks over a RuleSpec and its text.

Severity:

- ``error``: a careful reader cannot tell how an edge case settles.
- ``warn``: a pattern that has caused real disputes (docs/dispute-cases.md).
- ``info``: worth showing a trader, not a defect.

Each finding names the rule, says what is missing in one sentence and, where
it can, points at the text that triggered it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass

from rrlint.extract import extract, rule_region
from rrlint.schema import NOT_STATED, RuleSpec, Span


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    category: str
    message: str
    span: Span | None = None

    def to_dict(self) -> dict:
        return asdict(self)


# Category of each rule, as used to label disputes (docs/dispute-cases.md).
CATEGORIES = {
    "RR001": "time_boundary",
    "RR002": "time_boundary",
    "RR003": "trigger_basis",
    "RR004": "source_hierarchy",
    "RR005": "source_hierarchy",
    "RR006": "revision",
    "RR007": "vague_predicate",
    "RR008": "other",
    "RR009": "discretion",
    "RR010": "carve_out",
    "RR011": "source_hierarchy",
    "RR012": "vague_predicate",
    "RR013": "trigger_basis",
}


def _value(spec: RuleSpec, name: str):
    field = spec.get(name)
    return None if field is None else field.value


def _span(spec: RuleSpec, name: str) -> Span | None:
    field = spec.get(name)
    return None if field is None else field.span


Check = Callable[[RuleSpec, str], list[Finding]]
CHECKS: list[tuple[str, Check]] = []


def check(rule: str) -> Callable[[Check], Check]:
    def register(fn: Check) -> Check:
        CHECKS.append((rule, fn))
        return fn

    return register


def _f(rule: str, severity: str, message: str, span: Span | None = None) -> Finding:
    return Finding(rule, severity, CATEGORIES[rule], message, span)


_DEADLINE = r"\b(?:by|before|after|between|within|during|until|prior to)\b|<date>|<time period>"


@check("RR001")
def no_time_zone(spec: RuleSpec, text: str) -> list[Finding]:
    if _value(spec, "unzoned_time") == "yes":
        return [
            _f(
                "RR001",
                "error",
                "A time that decides the outcome has no time zone.",
                _span(spec, "unzoned_time"),
            )
        ]
    if _value(spec, "timezone") == [] and re.search(_DEADLINE, text, re.I):
        return [_f("RR001", "warn", "The rule has a deadline but names no time zone.")]
    return []


@check("RR002")
def boundary_inclusivity(spec: RuleSpec, text: str) -> list[Finding]:
    if _value(spec, "window_inclusive") == NOT_STATED and re.search(_DEADLINE, text, re.I):
        return [
            _f(
                "RR002",
                "warn",
                "The rule does not say whether the first and last moments of the period count.",
            )
        ]
    return []


@check("RR003")
def trigger_basis(spec: RuleSpec, text: str) -> list[Finding]:
    value = _value(spec, "trigger_basis")
    if value == NOT_STATED:
        return [
            _f(
                "RR003",
                "warn",
                "The rule does not say whether the event must happen, be announced, be reported "
                "or be confirmed by the deadline.",
            )
        ]
    if isinstance(value, list) and len(value) > 1:
        return [
            _f(
                "RR003",
                "info",
                f"More than one trigger can resolve the contract: {', '.join(value)}. An event "
                "announced in time but taking place later, or the reverse, may be disputed.",
                _span(spec, "trigger_basis"),
            )
        ]
    return []


@check("RR004")
def source_hierarchy(spec: RuleSpec, text: str) -> list[Finding]:
    primary = _value(spec, "source_primary")
    if primary in (None, NOT_STATED):
        return [_f("RR004", "error", "No resolution source is named.")]
    kind = _value(spec, "source_kind")
    several = _value(spec, "source_fallbacks") == "stated"
    ordered = _value(spec, "source_order") == "hierarchical"
    if kind == "media_consensus" and not ordered:
        return [
            _f(
                "RR004",
                "warn",
                "The outcome rests on media reporting with no rule for conflicting reports.",
                _span(spec, "source_primary"),
            )
        ]
    if several and not ordered and re.search(r"Source Agencies are|Sources:", text):
        return [
            _f(
                "RR004",
                "warn",
                "Several sources are named but none is said to prevail when they disagree.",
                _span(spec, "source_fallbacks"),
            )
        ]
    return []


@check("RR005")
def no_fallback(spec: RuleSpec, text: str) -> list[Finding]:
    primary = _value(spec, "source_primary")
    if primary not in (None, NOT_STATED) and _value(spec, "source_fallbacks") == NOT_STATED:
        return [
            _f(
                "RR005",
                "warn",
                f"Only one source ({primary}) is named and nothing says what happens if it is "
                "late, wrong or discontinued.",
                _span(spec, "source_primary"),
            )
        ]
    return []


@check("RR006")
def revisions(spec: RuleSpec, text: str) -> list[Finding]:
    if _value(spec, "source_kind") == "official_data" and _value(spec, "revisions") == NOT_STATED:
        return [
            _f(
                "RR006",
                "warn",
                "The source publishes data that can be revised, but the rule does not say which "
                "release counts.",
            )
        ]
    return []


@check("RR007")
def vague_terms(spec: RuleSpec, text: str) -> list[Finding]:
    terms = _value(spec, "vague_terms") or []
    return [
        _f(
            "RR007",
            "warn",
            f'"{term}" decides the outcome and is not defined in the rule.',
            _span(spec, "vague_terms"),
        )
        for term in terms
    ]


@check("RR008")
def precision(spec: RuleSpec, text: str) -> list[Finding]:
    if _value(spec, "comparator") and _value(spec, "precision") == NOT_STATED:
        return [
            _f(
                "RR008",
                "info",
                "The rule compares a number with a threshold but does not say how the number is "
                "rounded.",
                _span(spec, "comparator"),
            )
        ]
    return []


@check("RR009")
def discretion(spec: RuleSpec, text: str) -> list[Finding]:
    if _value(spec, "discretion") == "stated":
        return [
            _f(
                "RR009",
                "info",
                "The venue can review or decide the outcome at its discretion.",
                _span(spec, "discretion"),
            )
        ]
    return []


@check("RR010")
def carve_outs(spec: RuleSpec, text: str) -> list[Finding]:
    value = _value(spec, "carve_out")
    if not isinstance(value, list):
        return []
    serious = [v for v in value if v in ("death", "last_traded_price", "void")]
    severity = "warn" if serious else "info"
    return [
        _f(
            "RR010",
            severity,
            f"Special settlement applies in some cases: {', '.join(value)}. A Yes event can "
            "still pay less than $1.",
            _span(spec, "carve_out"),
        )
    ]


@check("RR011")
def non_binding_only(spec: RuleSpec, text: str) -> list[Finding]:
    if _value(spec, "source_binding") == "non_binding_instructions" and _value(
        spec, "source_primary"
    ) in (None, NOT_STATED):
        return [
            _f(
                "RR011",
                "warn",
                "The only place the source appears is in instructions the rule calls non-binding.",
                _span(spec, "source_binding"),
            )
        ]
    return []


_MENTION = r"\b(?:say|says|said|mention(?:s|ed)?|utter)\b"
_WORD_FORMS = r"plural|possessive|homophone|tense|compound|variant|form of the word|exact word"


@check("RR012")
def mention_word_forms(spec: RuleSpec, text: str) -> list[Finding]:
    q = _value(spec, "question") or ""
    if re.search(_MENTION, q, re.I) and not re.search(_WORD_FORMS, text, re.I):
        return [
            _f(
                "RR012",
                "warn",
                "A mention contract with no rule on word forms (plurals, possessives, "
                "homophones, compounds).",
            )
        ]
    return []


_PROCESS = r"\b(?:law|bill|ban(?:ned)?|approv\w*|etf|regulation|executive order|treaty|deal|rule)\b"
_STEP = (
    r"signed|enacted|become law|becomes law|in effect|take[sn]? effect|effective|published in "
    r"the Federal Register|final rule|approval order|issued"
)


@check("RR013")
def process_step(spec: RuleSpec, text: str) -> list[Finding]:
    q = _value(spec, "question") or ""
    if re.search(_PROCESS, q, re.I) and not re.search(_STEP, text, re.I):
        return [
            _f(
                "RR013",
                "warn",
                "The question is about a legal or administrative process but the rule does not "
                "say which step counts (passed, signed, effective, enforced).",
            )
        ]
    return []


def lint_spec(spec: RuleSpec, text: str) -> list[Finding]:
    start, end = rule_region(text)
    region = re.sub(r"\s+", " ", text[start:end])
    findings: list[Finding] = []
    for _, fn in CHECKS:
        findings.extend(fn(spec, region))
    order = {"error": 0, "warn": 1, "info": 2}
    return sorted(findings, key=lambda f: (order[f.severity], f.rule))


def lint(text: str, venue: str | None = None) -> tuple[RuleSpec, list[Finding]]:
    spec = extract(text, venue)
    return spec, lint_spec(spec, text)
