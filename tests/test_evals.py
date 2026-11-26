from rrlint.eval_lint import precision_sample, stats
from rrlint.eval_pairs import run

# Synthetic rule written for these tests.
RULE = """APPENDIX A – CONTRACT TERMS AND CONDITIONS
Official Product Name: "Will the widget index be <above/below> <value> on <date>?"
Underlying: The Underlying for this Contract is the widget index for <date>.
Source Agency: The Source Agencies are, in hierarchical order, the Example Bureau of
Statistics and Other Data Co.
Payout Criterion: The Payout Criterion for the Contract encompasses the Expiration Values
that the widget index is <above/below> <value> on <date>.
Expiration time: The Expiration time of the Contract shall be 10:00 AM ET.
"""


def test_synthetic_pairs_detect_the_edited_field():
    result = run({"x": RULE})
    p = result["perturbations"]
    assert p["timezone"]["detected"] == 1
    assert p["whitespace"]["clean"] == 1
    assert p["wording"]["clean"] == 1


def test_false_alarm_stats_and_sample_cap():
    summary, findings = stats({"a": RULE, "b": "A market about a suit before June 30."})
    assert summary["filings"] == 2
    assert findings and all(f["severity"] in ("error", "warn") for f in findings)
    many = [
        {"filing": str(i), "rule": "RR005", "severity": "warn", "message": "m"} for i in range(30)
    ]
    many += [
        {"filing": str(i), "rule": "RR007", "severity": "warn", "message": "m"} for i in range(30)
    ]
    sample = precision_sample(many, size=12)
    assert len(sample) == 8  # at most 12 // 3 = 4 per rule, two rules
