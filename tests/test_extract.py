from rrlint.extract import extract
from rrlint.schema import NOT_STATED

# Synthetic rules written for these tests, in the two filing layouts.
KALSHI_LIKE = """APPENDIX A – CONTRACT TERMS AND CONDITIONS
Official Product Name: "Will the widget index be <above/below/between> <value> on <date>?"
Underlying: The Underlying for this Contract is the widget index published by the Example
Bureau of Statistics for <date>. Revisions to the Underlying made after
Expiration will not be accounted for in determining the Expiration Value.
Instructions: The Underlying can be found at example.gov. These instructions on how to access
the Underlying are provided for convenience only and are not part of the binding Terms.
Source Agency: The Source Agency is the Example Bureau of Statistics.
Payout Criterion: The Payout Criterion for the Contract encompasses the Expiration Values
that the widget index is <above/below/between> <value> before <time> on <date>.
Expiration Date: The Expiration Date of the Contract shall be the sooner of the first
10:00 AM ET following the occurrence of an event or one week after <date>.
Contingencies: Before Settlement, Kalshi may, at its sole discretion, initiate the Market
Outcome Review Process. If a natural person who is the subject dies, Kalshi may settle at the
last traded price.
APPENDIX B – TRADING PROHIBITIONS
The Exchange will not list a strike on a suit.
"""

PMUS_LIKE = """Terms & Conditions
Product Name: Will Example Corp officially launch its token by June 30, 2027?
Sources
In determining the Contract Outcome, the Exchange will reference the following hierarchy:
● Primary Source: Example Data Co.
● Secondary Source: Other Data Co.
Expiration Date and Time
Unless otherwise provided, the Expiration Date will be the earlier of: (i) the day of the
release of the qualifying data by the designated Source; or (ii) 7 days after June 30, 2027.
The Expiration Time will be 11:59:59 PM ET on the Expiration Date.
Payout Condition
The Payout Condition for the Contract is met if Example Corp officially launches the token
by June 30, 2027, as first published by the Source.
"""


def test_kalshi_like_fields():
    spec = extract(KALSHI_LIKE, venue="KEX")
    assert spec.source_primary.value == "example bureau of statistics"
    assert spec.source_kind.value == "official_data"
    assert spec.source_fallbacks.value == NOT_STATED
    assert spec.source_binding.value == "non_binding_instructions"
    assert spec.timezone.value == ["ET"]
    assert spec.unzoned_time.value == "yes"  # <time> has no zone
    assert spec.comparator.value == ["<", ">", "between"]
    assert spec.revisions.value == "latest_before_expiration"
    assert spec.early_expiration.value == "yes"
    assert spec.carve_out.value == ["death", "last_traded_price"]
    assert spec.discretion.value == "stated"
    assert spec.vague_terms.value == []  # Appendix B is outside the rule


def test_pmus_like_fields():
    spec = extract(PMUS_LIKE, venue="QCEX")
    assert spec.source_primary.value == "example data co"
    assert spec.source_order.value == "hierarchical"
    assert spec.revisions.value == "first_release"
    assert spec.early_expiration.value == "yes"  # "by <date>" contract
    assert spec.vague_terms.value == ["launch"]


def test_spans_point_at_the_evidence():
    spec = extract(KALSHI_LIKE)
    for name in ("source_primary", "source_binding", "revisions", "carve_out", "discretion"):
        field = spec.get(name)
        assert field.span is not None, name
        assert KALSHI_LIKE[field.span.start : field.span.end].strip(), name
    s = spec.source_primary.span
    assert KALSHI_LIKE[s.start : s.end] == "the Example Bureau of Statistics"


def test_free_text_without_sections():
    spec = extract("This market resolves Yes if Zelensky wears a suit before July 1.")
    assert spec.source_primary.value == NOT_STATED
    # With no labelled payout criterion, the whole text is the criterion.
    assert spec.vague_terms.value == ["suit"]
