from collections import Counter

from rrlint.gold import category_of, select


def test_category_of():
    assert category_of("Will the high temperature in <city> be above <value>?") == "weather"
    assert category_of("Will Bitcoin be above <price>?") == "crypto"
    assert category_of("Something else entirely") == "other"


def test_select_sizes_split_and_seen_filings():
    cands = [
        {"org": "KEX", "filing_id": i, "title": t}
        for i, t in enumerate(["snow"] * 30 + ["bitcoin"] * 30 + ["album"] * 2, start=1)
    ]
    cands.append({"org": "KEX", "filing_id": 47832, "title": "Will student debt be forgiven?"})
    cands += [{"org": "QCEX", "filing_id": 1000 + i, "title": "rain"} for i in range(30)]
    sel = select(cands)
    counts = Counter((s["org"], s["split"]) for s in sel)
    assert counts[("KEX", "dev")] + counts[("KEX", "test")] == 40
    assert counts[("QCEX", "dev")] == counts[("QCEX", "test")] == 10
    assert {s["category"] for s in sel if s["org"] == "KEX"} >= {"weather", "crypto", "culture"}
    assert all(s["split"] == "dev" for s in sel if s["filing_id"] == 47832)
    assert select(cands) == sel
