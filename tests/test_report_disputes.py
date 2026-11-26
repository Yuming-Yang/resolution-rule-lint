from rrlint.eval_disputes import evaluate
from rrlint.report import markdown, to_html


def test_dispute_recall_counts_category_matches():
    cases = [
        {
            "case": "a",
            "venue": "PM",
            "text_kind": "quote",
            "in_scope": ["vague_predicate"],
            "text": "Will the minister wear a suit before July?",
        },
        {
            "case": "b",
            "venue": "K",
            "text_kind": "quote",
            "in_scope": ["carve_out"],
            "text": "Will the minister wear a suit before July?",
        },
        {"case": "c", "venue": "", "text_kind": "unavailable", "in_scope": [], "text": None},
    ]
    result = evaluate(cases, lambda c: c["text"])
    assert result["overall"] == {"recalled": 1, "cases": 2, "recall": 0.5}
    assert result["excluded"] == ["c"]
    assert result["excluding_vague_only_cases"]["cases"] == 1


def test_report_markdown_and_html():
    quality = {"Kalshi 2026": {"filings": 4, "Venue discretion clause (RR009)": 2}}
    amend = {
        "redlines": 2,
        "with_resolution_change": 1,
        "fields": {"source_primary": 1},
        "kalshi_amendments_per_year": {"2026": 3},
        "kalshi_straightforward_per_year": {},
    }
    md = markdown(quality, amend)
    assert "| Venue discretion clause (RR009) | 50% |" in md
    page = to_html(md)
    assert page.startswith("<!doctype html>") and "<table>" in page and "50%" in page
