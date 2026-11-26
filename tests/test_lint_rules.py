"""One positive and one negative synthetic case per lint rule."""

import pytest

from rrlint.lint import CATEGORIES, lint

HEAD = "APPENDIX A – CONTRACT TERMS AND CONDITIONS\n"
GOOD_SOURCE = (
    "Source Agency: The Source Agencies are, in hierarchical order, the Example Bureau of "
    "Statistics and Other Data Co.\n"
)

CASES = {
    "RR001": (
        "Official Product Name: Will X happen before <time> on <date>?\n"
        "Payout Criterion: The Payout Criterion is met if X happens before <time> on <date>.",
        "Official Product Name: Will X happen before <time> on <date>?\nAll times are "
        "interpreted in Eastern Time (ET).\nPayout Criterion: The Payout Criterion is met if X "
        "happens before <time> on <date>.",
    ),
    "RR002": (
        "Payout Criterion: The Payout Criterion is met if X happens before <date>.",
        "Payout Criterion: The Payout Criterion is met if X happens on or before <date>.",
    ),
    "RR003": (
        "Payout Criterion: The Payout Criterion is met if X before <date>.",
        "Payout Criterion: The Payout Criterion is met if X is officially announced before <date>.",
    ),
    "RR004": (
        "This market resolves Yes if X. The resolution source will be a consensus of credible "
        "reporting.",
        GOOD_SOURCE + "Payout Criterion: The Payout Criterion is met if X.",
    ),
    "RR005": (
        "Source Agency: The Source Agency is the Example Bureau.\nPayout Criterion: met if X.",
        GOOD_SOURCE + "Payout Criterion: met if X.",
    ),
    "RR006": (
        "Source Agency: The Source Agency is the Example Bureau of Statistics.\n"
        "Payout Criterion: The Payout Criterion is met if the index is above 5.",
        "Source Agency: The Source Agency is the Example Bureau of Statistics.\n"
        "Payout Criterion: The Payout Criterion is met if the index, as first published, is "
        "above 5.",
    ),
    "RR007": (
        "Payout Criterion: The Payout Criterion is met if the minister wears a suit.",
        "Payout Criterion: The Payout Criterion is met if the minister wears a tie.",
    ),
    "RR008": (
        "Payout Criterion: The Payout Criterion is met if the index is above <value>.",
        "Payout Criterion: The Payout Criterion is met if the index is above <value>, rounded "
        "to one decimal place.",
    ),
    "RR009": (
        "Contingencies: Kalshi may, at its sole discretion, initiate the Market Outcome Review.",
        "Contingencies: none.",
    ),
    "RR010": (
        "Payout Criterion: met if X. If the person dies, Kalshi may settle at the last traded "
        "price.",
        "Payout Criterion: met if X.",
    ),
    "RR011": (
        "Instructions: These instructions on how to access the Underlying are provided for "
        "convenience only.\nPayout Criterion: met if X.",
        "Instructions: These instructions on how to access the Underlying are provided for "
        "convenience only.\n" + GOOD_SOURCE + "Payout Criterion: met if X.",
    ),
    "RR012": (
        "Official Product Name: Will the speaker say <word> during <event>?\n",
        "Official Product Name: Will the speaker say <word> during <event>?\nPlural and "
        "possessive forms of the word count.\n",
    ),
    "RR013": (
        "Official Product Name: Will the ban take hold before <date>?\n",
        "Official Product Name: Will the ban take hold before <date>?\nThe ban counts once the "
        "law is signed and in effect.\n",
    ),
}


def test_every_rule_has_a_case():
    assert set(CASES) == set(CATEGORIES)


@pytest.mark.parametrize("rule", sorted(CASES))
def test_rule_fires_on_positive_and_not_on_negative(rule):
    positive, negative = CASES[rule]
    _, fired = lint(HEAD + positive)
    _, quiet = lint(HEAD + negative)
    assert rule in {f.rule for f in fired}, rule
    assert rule not in {f.rule for f in quiet}, rule
