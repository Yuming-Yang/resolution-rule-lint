import json

from rrlint.cftc import ListingRow
from rrlint.corpus import index_path, write_jsonl
from rrlint.report_corpus import corpus_markdown


def test_corpus_markdown_from_small_index(tmp_path):
    data = tmp_path / "data"
    for org, title in [("KEX", "Snowfall in <city>"), ("QCEX", "Snowfall Contracts")]:
        for kind in ("products", "amendments"):
            row = ListingRow(1, kind, org, title, "Certified", "2026-01-02", subcategory="Weather")
            write_jsonl(index_path(org, kind, data), [row.to_dict()])
    (data / "sample.json").write_text(json.dumps({"seed": 0, "filings": {"KEX-products": [1]}}))
    text = corpus_markdown(data)
    assert "| Kalshi | products | 1 | 1 | 0 | 2026-01-02 to 2026-01-02 |" in text
    assert "| snowfall | 1 | 1 |" in text
    assert "1 of " in text  # one two-sided topic
