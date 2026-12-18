"""Build the offline revision demo: ``uv run python examples/revision-demo/build.py``.

Two synthetic contracts ask the same question and differ in one clause: one
settles on the first published figure, the other on the latest figure shown at
expiration. The page lets a reader move a revision in time and value, move the
cutoff, and see which observation each contract selects.

The rule fields and the comparison come from ``rrlint.extract.extract`` and
``rrlint.diff.diff`` run on the two text files here. ``resolve`` then applies
those fields to a synthetic event stream; it is demo code, not part of rrlint,
and it answers "Unknown" whenever the fields or the stream do not decide the
outcome. Every state the page can show is computed here and stored in the
page, so the page itself only looks results up.
"""

from __future__ import annotations

import argparse
import itertools
import json
import operator
import webbrowser
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from rrlint.diff import diff, same_source
from rrlint.extract import extract
from rrlint.schema import NOT_STATED, RuleSpec

HERE = Path(__file__).parent
TEMPLATE = HERE / "template.html"
OUTPUT = HERE / "index.html"
CONTRACTS = (
    ("A", "First release", "first-release.txt"),
    ("B", "Latest before expiry", "latest-before-expiry.txt"),
)

# ------------------------------------------------------------ the synthetic scenario
# Nothing below is extracted from the terms; the page lists it as an assumption.

SOURCE = "Northfield Statistics Office"
THRESHOLD = 50  # tenths: the strike is 5
EXPIRY = datetime(2031, 4, 12, 12, 0, tzinfo=UTC)  # as written in both terms
FIRST_RELEASE = (-96, 49)  # hours from EXPIRY, tenths: 4.9 on 8 April
# A wall-clock time with no zone can be anywhere from UTC+14 to UTC-12.
ZONE_EARLIEST, ZONE_LATEST = -14, 12

REVISION_HOURS = list(range(-72, 49, 6))
REVISION_VALUES = list(range(45, 56))
CUTOFF_HOURS = list(range(-24, 25, 6))
SOURCE_MODES = (
    ("all", "Both records name the source"),
    ("revision_unnamed", "The revision names no source"),
    ("none", "No record names the source"),
)
ZONE_MODES = (("utc", "UTC, stated"), ("none", "No time zone stated"))

PRESETS = (
    ("Revised before expiry", (-24, 51, 0, "all", "utc")),
    ("Revised after expiry", (12, 51, 0, "all", "utc")),
    ("Revised to exactly 5", (-24, 50, 0, "all", "utc")),
    ("Revised at the cutoff instant", (0, 51, 0, "all", "utc")),
    ("Revision names no source", (-24, 51, 0, "revision_unnamed", "utc")),
    ("No record names the source", (-24, 51, 0, "none", "utc")),
    ("Time zone missing near the cutoff", (-6, 51, 0, "all", "none")),
)

ASSUMPTIONS = (
    "The two terms, the Northfield Statistics Office, the Harbor Throughput Index and every "
    "figure and timestamp are invented for this demo. They are not any venue's text or data.",
    "rrlint extracts the comparator, the revision policy, the source and the expiration text. "
    "It does not extract the strike or parse the expiration into an instant, so the strike (5) "
    "and the cutoff are scenario inputs. The cutoff slider starts at the expiration written in "
    "the terms and replaces it when moved.",
    "The first release is fixed at 4.9, published 8 Apr 2031 12:00 UTC. The page changes only "
    "the revision and the cutoff.",
    "A record counts for a contract only if it names the contract's source (matched with "
    "rrlint's own source comparison) and was published by the cutoff.",
    "A record that names no source, a timestamp with no zone that could fall on either side of "
    "the cutoff (UTC-12 to UTC+14), and a record stamped exactly at the cutoff when the rule "
    "does not say whether the boundary counts are each read both ways. If the readings "
    "disagree, the outcome is Unknown.",
    "The demo resolves only a single >, >=, <, <= or == comparator with the first_release or "
    "latest_before_expiration policy. Any other extraction gives Unknown.",
    "This shows how two rule texts can split on the same data. It is not a statement about how "
    "any venue settles.",
)

# ------------------------------------------------------------ applying a rule to the stream

OPS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
}
POLICIES = {
    "first_release": ("first", "The rule keeps the first published figure"),
    "latest_before_expiration": ("latest", "The rule uses the latest figure shown at expiration"),
}


@dataclass(frozen=True)
class Record:
    """One published figure. ``hours`` counts from EXPIRY; ``value`` is in tenths."""

    id: str
    label: str
    hours: int
    value: int
    source: str | None = SOURCE
    zone: str | None = "UTC"


def tenths(value: int) -> str:
    return f"{value / 10:.1f}"


def stream(hours: int, value: int, source_mode: str = "all", zone_mode: str = "utc") -> list:
    return [
        Record(
            "first",
            "first release",
            *FIRST_RELEASE,
            source=None if source_mode == "none" else SOURCE,
        ),
        Record(
            "revision",
            "revision",
            hours,
            value,
            source=SOURCE if source_mode == "all" else None,
            zone="UTC" if zone_mode == "utc" else None,
        ),
    ]


def unsupported(spec: RuleSpec) -> str | None:
    """Why the demo cannot apply this extraction, or None if it can."""
    source, comparator, revisions = spec.source_primary, spec.comparator, spec.revisions
    if source is None or not source.stated:
        return "rrlint found no named source in the rule."
    if comparator is None or len(comparator.value) != 1 or comparator.value[0] not in OPS:
        found = ", ".join(comparator.value) if comparator and comparator.value else "none"
        return f"The demo needs exactly one threshold comparator; rrlint extracted: {found}."
    if revisions is None or revisions.value not in POLICIES:
        found = "not stated" if revisions is None or not revisions.stated else revisions.value
        return (
            f"rrlint extracted revisions = {found}; the demo resolves only first_release and "
            "latest_before_expiration."
        )
    return None


def membership(spec: RuleSpec, record: Record, cutoff: int) -> tuple[str, str]:
    """Whether a record counts for the rule: ("in" | "out" | "uncertain", why)."""
    doubts = []
    if record.source is None:
        doubts.append("it names no source")
    elif not same_source(spec.source_primary.value, record.source):
        return "out", "it comes from a source the rule does not name"
    if record.zone is None:
        if record.hours + ZONE_EARLIEST > cutoff:
            return "out", "it was published after the cutoff in every time zone"
        if record.hours + ZONE_LATEST >= cutoff:
            doubts.append("its timestamp has no zone and could fall on either side of the cutoff")
    elif record.hours > cutoff:
        return "out", "it was published after the cutoff"
    elif record.hours == cutoff:
        inclusive = spec.window_inclusive
        doubts.append(
            "it is stamped exactly at the cutoff and the rule does not say whether the boundary "
            "counts"
            if inclusive is None or not inclusive.stated
            else "it is stamped exactly at the cutoff"
        )
    if doubts:
        return "uncertain", " and ".join(doubts)
    return "in", ""


def resolve(spec: RuleSpec, records: list[Record], cutoff: int) -> dict:
    """Apply the extracted fields to the stream. Never guesses: undecided is "Unknown"."""
    reason = unsupported(spec)
    if reason:
        return {
            "outcome": "Unknown",
            "selected": [],
            "reason": reason,
            "records": {r.id: ["not used", "the rule is not supported"] for r in records},
        }
    op = spec.comparator.value[0]
    pick, policy = POLICIES[spec.revisions.value]
    status = {r.id: membership(spec, r, cutoff) for r in records}
    doubtful = [r for r in records if status[r.id][0] == "uncertain"]
    certain = [r for r in records if status[r.id][0] == "in"]

    # One reading per way of counting or dropping each doubtful record.
    chosen, outcomes = set(), set()
    for keep in itertools.product((False, True), repeat=len(doubtful)):
        counted = certain + [r for r, k in zip(doubtful, keep, strict=True) if k]
        if not counted:
            outcomes.add(None)
            continue
        ordered = sorted(counted, key=lambda r: r.hours)
        record = ordered[0] if pick == "first" else ordered[-1]
        chosen.add(record.id)
        outcomes.add("Yes" if OPS[op](record.value, THRESHOLD) else "No")
    known = len(outcomes) == 1 and None not in outcomes
    by_id = {r.id: r for r in records}
    strike = tenths(THRESHOLD).removesuffix(".0")

    def test(record_id: str) -> str:
        r = by_id[record_id]
        result = "true" if OPS[op](r.value, THRESHOLD) else "false"
        equal = " (equal to the strike)" if r.value == THRESHOLD else ""
        return f"{r.label} {tenths(r.value)} {op} {strike} is {result}{equal}"

    if known:
        outcome = next(iter(outcomes))
        reason = f"{policy}: " + "; ".join(test(i) for i in sorted(chosen)) + f", so {outcome}."
        if len(chosen) > 1 or any(by_id[i] in doubtful for i in chosen):
            reason += " The outcome is the same under every reading of the uncertain record."
    else:
        outcome = "Unknown"
        doubts = "; ".join(f"the {r.label}: {status[r.id][1]}" for r in doubtful)
        gives = sorted("no usable figure" if o is None else o for o in outcomes)
        reason = (
            f"{policy}, but the stream does not settle which figure that is ({doubts}). "
            f"The readings give: {', '.join(gives)}."
        )

    notes = {}
    for r in records:
        state, why = status[r.id]
        if r.id in chosen:
            label = "selected" if known and len(chosen) == 1 else "candidate"
            note = f"read both ways: {why}" if state == "uncertain" else ""
        elif state == "in":
            label = "not used"
            note = (
                "a later figure; this rule keeps the first"
                if pick == "first"
                else "superseded by a later figure"
            )
        elif state == "uncertain":
            label, note = "not used", f"{why}; it would not be the selected figure either way"
        else:
            label, note = "not used", why
        notes[r.id] = [label, note]
    return {"outcome": outcome, "selected": sorted(chosen), "reason": reason, "records": notes}


def compare(a: dict, b: dict, difference: str) -> dict:
    """Whether the two outcomes split, and why, in one sentence."""
    if "Unknown" in (a["outcome"], b["outcome"]):
        who = " and ".join(k for k, r in (("A", a), ("B", b)) if r["outcome"] == "Unknown")
        return {
            "relation": "unknown",
            "why": f"The outcome of {who} is unknown, so the demo does not say whether the "
            "contracts split.",
        }
    if a["outcome"] != b["outcome"]:
        return {
            "relation": "diverge",
            "why": f"rrlint diff reports {difference}. Here that difference decides the outcome: "
            f"A settles {a['outcome']} on the first figure and B settles {b['outcome']} on the "
            "revision, which crossed the threshold before the cutoff.",
        }
    if a["selected"] == b["selected"]:
        why = "both contracts select the same figure, because the revision does not count for B"
    else:
        why = "the two selected figures fall on the same side of the threshold"
    return {
        "relation": "agree",
        "why": f"rrlint diff still reports {difference}, but it does not change the outcome "
        f"here: {why}.",
    }


# ------------------------------------------------------------ the page payload

SHOWN_FIELDS = (
    "source_primary",
    "trigger_basis",
    "comparator",
    "revisions",
    "window_inclusive",
    "timezone",
    "expiration",
)


def _shown(value) -> str:
    if value == NOT_STATED:
        return "not stated"
    if isinstance(value, list):
        return ", ".join(value) if value else "none"
    return str(value)


def segments(text: str, spans: dict[str, tuple[int, int]]) -> list[dict]:
    """Cut the text at every span boundary; each piece lists the fields that cover it."""
    cuts = sorted({0, len(text), *(p for span in spans.values() for p in span)})
    return [
        {"text": text[s:e], "fields": [n for n, (a, b) in spans.items() if a <= s and e <= b]}
        for s, e in itertools.pairwise(cuts)
    ]


def contract(key: str, name: str, filename: str) -> dict:
    text = (HERE / filename).read_text()
    spec = extract(text)
    fields, spans = [], {}
    for field_name in SHOWN_FIELDS:
        f = spec.get(field_name)
        if f is None:
            fields.append(
                {"name": field_name, "value": "not extracted", "pattern": "", "quote": ""}
            )
            continue
        quote = ""
        if f.span:
            spans[field_name] = (f.span.start, f.span.end)
            quote = " ".join(text[f.span.start : f.span.end].split())
        fields.append(
            {"name": field_name, "value": _shown(f.value), "pattern": f.pattern, "quote": quote}
        )
    return {
        "key": key,
        "name": name,
        "file": filename,
        "text": text,
        "segments": segments(text, spans),
        "fields": fields,
        "spec": spec.to_dict(),
    }


def _when(hours: int, zone: bool = True) -> str:
    moment = EXPIRY + timedelta(hours=hours)
    stamp = f"{moment.day} {moment:%b %Y %H:%M}"
    return f"{stamp} UTC" if zone else stamp


def states():
    return itertools.product(
        REVISION_HOURS, REVISION_VALUES, CUTOFF_HOURS, [m for m, _ in SOURCE_MODES], ZONE_MODES
    )


def payload() -> dict:
    contracts = [contract(*c) for c in CONTRACTS]
    texts = [c["text"] for c in contracts]
    specs = [extract(t) for t in texts]
    result = diff(*texts)
    difference = (
        "; ".join(f"{d.field} ({d.a} vs {d.b})" for d in result.differences)
        or f"no material difference (verdict: {result.verdict})"
    )

    table, index = {}, []
    for hours, value, cutoff, source_mode, (zone_mode, _) in states():
        records = stream(hours, value, source_mode, zone_mode)
        a, b = (resolve(spec, records, cutoff) for spec in specs)
        entry = {"a": a, "b": b, **compare(a, b, difference)}
        key = json.dumps(entry, sort_keys=True)
        index.append(table.setdefault(key, len(table)))

    def position(preset) -> list[int]:
        hours, value, cutoff, source_mode, zone_mode = preset
        return [
            REVISION_HOURS.index(hours),
            REVISION_VALUES.index(value),
            CUTOFF_HOURS.index(cutoff),
            [m for m, _ in SOURCE_MODES].index(source_mode),
            [m for m, _ in ZONE_MODES].index(zone_mode),
        ]

    return {
        "assumptions": list(ASSUMPTIONS),
        "strike": tenths(THRESHOLD).removesuffix(".0"),
        "contracts": contracts,
        "diff": result.to_dict(),
        "diff_command": "uv run rrlint diff --json "
        + " ".join(f"examples/revision-demo/{c[2]}" for c in CONTRACTS),
        "first": {
            "hours": FIRST_RELEASE[0],
            "when": _when(FIRST_RELEASE[0]),
            "value": tenths(FIRST_RELEASE[1]),
            "source": SOURCE,
        },
        "source": SOURCE,
        "zone_range": [ZONE_EARLIEST, ZONE_LATEST],
        "controls": {
            "hours": REVISION_HOURS,
            "when": [_when(h) for h in REVISION_HOURS],
            "when_unzoned": [_when(h, zone=False) for h in REVISION_HOURS],
            "values": [tenths(v) for v in REVISION_VALUES],
            "cutoff_hours": CUTOFF_HOURS,
            "cutoff_when": [_when(h) for h in CUTOFF_HOURS],
            "sources": [{"key": k, "label": label} for k, label in SOURCE_MODES],
            "zones": [{"key": k, "label": label} for k, label in ZONE_MODES],
        },
        "presets": [{"label": label, "state": position(p)} for label, p in PRESETS],
        "results": [json.loads(k) for k in table],
        "index": index,
    }


def render_html(data: dict) -> str:
    """One self-contained page: no external scripts, styles, fonts or requests."""
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    blob = blob.replace("</", "<\\/").replace("<!--", "<\\!--")
    return TEMPLATE.read_text().replace("__DATA__", blob)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUTPUT, help="where to write the page")
    parser.add_argument("--open", action="store_true", help="open the page in a browser")
    args = parser.parse_args(argv)
    data = payload()
    args.out.write_text(render_html(data))
    print(f"wrote {args.out} ({len(data['index'])} precomputed states)")
    if args.open:
        webbrowser.open(args.out.resolve().as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
