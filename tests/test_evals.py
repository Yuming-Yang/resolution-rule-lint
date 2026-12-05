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


def test_judgement_summary_excludes_unclear_from_precision():
    from rrlint.eval_lint import format_judgements, judgement_summary

    rows = [{"judgement": "real"}] * 3 + [{"judgement": "false_alarm"}, {"judgement": "unclear"}]
    s = judgement_summary(rows)
    assert (s["real"], s["false_alarm"], s["unclear"]) == (3, 1, 1)
    assert s["precision"] == 0.75
    assert format_judgements(s, "x.jsonl")[-1] == "precision excluding unclear: 3/4 = 75.0%"


def test_judgement_summary_on_the_committed_sample():
    from pathlib import Path

    from rrlint.corpus import read_jsonl
    from rrlint.eval_lint import judgement_summary

    root = Path(__file__).resolve().parent.parent
    s = judgement_summary(read_jsonl(root / "eval" / "false-alarms" / "sample.jsonl"))
    assert (s["real"], s["false_alarm"], s["unclear"], s["unjudged"]) == (38, 10, 2, 0)
    assert (s["precision_numerator"], s["precision_denominator"]) == (38, 48)


def test_judgement_summary_without_judgements():
    from rrlint.eval_lint import format_judgements, judgement_summary

    s = judgement_summary([{"judgement": None}, {"judgement": None}])
    assert s["unjudged"] == 2 and s["precision"] is None
    assert "no finding judged" in format_judgements(s, "x.jsonl")[-1]


def test_synthetic_table_gives_controls_their_own_column():
    from rrlint.eval_pairs import synthetic_table

    lines = synthetic_table(run({"x": RULE}))
    header = [c.strip() for c in lines[0].strip("|").split("|")]
    assert header[-1] == "No difference (control)"
    rows = {
        line.split("|")[1].strip(): [c.strip() for c in line.split("|")[1:-1]] for line in lines[2:]
    }
    assert rows["whitespace"][3:] == ["—", "—", "100%"]
    assert rows["timezone"][3:] == ["100%", "100%", "—"]
