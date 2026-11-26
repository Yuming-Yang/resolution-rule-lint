from rrlint.card import card
from rrlint.diff import diff
from rrlint.lint import lint

# Synthetic rules written for these tests.
SUIT = (
    'This market will resolve to "Yes" if the minister is photographed wearing a suit between '
    "March 22 and June 30. The resolution source will be a consensus of credible reporting."
)

KALSHI_LIKE = """APPENDIX A – CONTRACT TERMS AND CONDITIONS
Official Product Name: "Will the widget index be <above/below> <value> on <date>?"
Underlying: The Underlying for this Contract is the widget index published by the Example
Bureau of Statistics for <date>, as first published. All times are interpreted in Eastern Time.
Source Agency: The Source Agencies are, in hierarchical order, the Example Bureau of
Statistics and Other Data Co.
<date>: "Between" is inclusive of both endpoints. Values are rounded to one decimal place.
Payout Criterion: The Payout Criterion for the Contract encompasses the Expiration Values that
the widget index is <above/below> <value> on <date>.
Expiration time: The Expiration time of the Contract shall be 10:00 AM ET.
"""


def rules(findings):
    return {f.rule for f in findings}


def test_suit_rule_gets_the_dispute_pattern_warnings():
    _, findings = lint(SUIT)
    assert {"RR001", "RR002", "RR003", "RR004", "RR005", "RR007"} <= rules(findings)
    vague = [f for f in findings if f.rule == "RR007"]
    assert vague[0].category == "vague_predicate" and '"suit"' in vague[0].message


def test_well_specified_rule_has_no_errors_or_source_warnings():
    _, findings = lint(KALSHI_LIKE)
    assert not [f for f in findings if f.severity == "error"]
    assert not rules(findings) & {"RR001", "RR002", "RR004", "RR005", "RR006", "RR007"}


def test_mention_and_process_checks():
    _, findings = lint('Official Product Name: Will the President say "tariff" before <date>?\n')
    assert "RR012" in rules(findings)
    _, findings = lint("Official Product Name: Will the TikTok ban happen before <date>?\n")
    assert "RR013" in rules(findings)


def test_diff_identical_and_reworded():
    assert diff(KALSHI_LIKE, KALSHI_LIKE).verdict == "equivalent"
    reworded = KALSHI_LIKE.replace("for <date>, as first", "for the <date>, as first")
    assert diff(KALSHI_LIKE, reworded).verdict == "worded_differently"


def test_diff_finds_one_changed_field_with_a_scenario():
    other = KALSHI_LIKE.replace("<above/below>", "<at least/below>")
    result = diff(KALSHI_LIKE, other)
    assert result.verdict == "materially_different"
    assert [d.field for d in result.differences] == ["comparator"]
    assert "threshold" in result.differences[0].scenario


def test_diff_never_calls_unextracted_fields_equivalent():
    result = diff("", "")
    assert result.verdict != "equivalent"


def test_card_mentions_source_and_ambiguities():
    spec, findings = lint(SUIT)
    text = card(spec, findings, title="Suit")
    assert "consensus of credible reporting" in text and "RR007" in text
