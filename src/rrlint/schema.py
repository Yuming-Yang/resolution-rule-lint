"""The ``RuleSpec`` schema: a resolution rule as structured fields.

Every field value is a :class:`Field`, which keeps the normalized value, the
character span in the source text that supports it, and the ID of the
extraction pattern that produced it. Two values are distinct on purpose:

- ``NOT_STATED``: the extractor read the relevant part of the text and the rule
  does not say. This is what the linter reports on.
- ``None`` (no Field at all): the extractor could not find the relevant part.
  The comparator treats this as "undetermined", never as a match.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

NOT_STATED = "not_stated"

SOURCE_KINDS = (
    "official_data",
    "official_statement",
    "media_consensus",
    "venue_determination",
    "oracle_vote",
    "other",
)
TRIGGER_BASES = ("occurs", "announced", "reported", "published_by_source", "confirmed")
REVISION_POLICIES = ("first_release", "as_of_expiration", "final", "corrections_window")
COMPARATORS = (">", ">=", "<", "<=", "==", "between")

# The fields compared by ``diff`` and scored by the extraction evaluation.
RESOLUTION_FIELDS = (
    "underlying",
    "source_primary",
    "source_kind",
    "source_fallbacks",
    "source_order",
    "source_binding",
    "window_kind",
    "window_inclusive",
    "timezone",
    "unzoned_time",
    "trigger_basis",
    "comparator",
    "precision",
    "revisions",
    "expiration",
    "early_expiration",
    "contingencies",
    "carve_out",
    "discretion",
    "vague_terms",
)


@dataclass(frozen=True)
class Span:
    start: int
    end: int


@dataclass(frozen=True)
class Field:
    value: Any
    span: Span | None = None
    pattern: str = ""

    @property
    def stated(self) -> bool:
        return self.value != NOT_STATED


@dataclass
class RuleSpec:
    """A resolution rule. Any attribute left as ``None`` was not extracted."""

    question: Field | None = None
    venue: str | None = None
    underlying: Field | None = None
    source_primary: Field | None = None
    source_kind: Field | None = None
    source_fallbacks: Field | None = None
    source_order: Field | None = None
    source_binding: Field | None = None
    window_kind: Field | None = None
    window_inclusive: Field | None = None
    timezone: Field | None = None
    unzoned_time: Field | None = None
    trigger_basis: Field | None = None
    comparator: Field | None = None
    precision: Field | None = None
    revisions: Field | None = None
    expiration: Field | None = None
    early_expiration: Field | None = None
    contingencies: Field | None = None
    carve_out: Field | None = None
    discretion: Field | None = None
    vague_terms: Field | None = None
    extra: dict[str, Field] = field(default_factory=dict)

    def get(self, name: str) -> Field | None:
        return getattr(self, name)

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v not in (None, {})}
