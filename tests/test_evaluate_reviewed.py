import json
from types import SimpleNamespace

from rrlint import evaluate as ev


def _label(filing_id, review=None, **fields):
    row = {"split": "test", "org": "KEX", "filing_id": filing_id}
    row.update({f: "not_stated" for f in ev.SCORED_FIELDS})
    row.update(fields)
    if review is not None:
        row["review"] = review
    return row


def _setup(tmp_path, monkeypatch, labels):
    (tmp_path / "labels.jsonl").write_text("".join(json.dumps(r) + "\n" for r in labels))
    data = tmp_path / "data"
    data.mkdir()
    docs = [
        {"org": r["org"], "filing_id": r["filing_id"], "role": "terms", "url": f"u{i}"}
        for i, r in enumerate(labels)
    ]
    (data / "documents.jsonl").write_text("".join(json.dumps(d) + "\n" for d in docs))
    monkeypatch.setattr(ev, "cached_text", lambda fetcher, url: url)
    # The extractor says not_stated for every field, so only `revisions` can differ.
    monkeypatch.setattr(
        ev,
        "extract",
        lambda text, venue: {f: SimpleNamespace(value="not_stated") for f in ev.SCORED_FIELDS},
    )
    return tmp_path / "labels.jsonl", data


def test_reviewed_only_scores_reviewed_rows_and_skips_unclear_fields(tmp_path, monkeypatch):
    labels = [
        _label(1, review={"date": "2026-12-05", "unclear": ["revisions"]}, revisions="final"),
        _label(2, review={"date": "2026-12-05", "unclear": []}, revisions="final"),
        _label(3, revisions="final"),  # not reviewed
    ]
    path, data = _setup(tmp_path, monkeypatch, labels)

    every = ev.evaluate(path, data, tmp_path / "cache", "test")
    assert every["filings"] == 3
    assert every["fields"]["revisions"] == {"correct": 0, "n": 3, "accuracy": 0.0}

    reviewed = ev.evaluate(path, data, tmp_path / "cache", "test", reviewed_only=True)
    assert reviewed["filings"] == 2
    assert reviewed["unclear_fields_not_scored"] == 1
    assert reviewed["fields"]["revisions"] == {"correct": 0, "n": 1, "accuracy": 0.0}
    n = sum(f["n"] for f in reviewed["fields"].values())
    assert n == 2 * len(ev.SCORED_FIELDS) - 1
    assert "1 field(s) left unclear" in ev.markdown(reviewed, pending_review=True)
    assert "draft labels, pending review" in ev.markdown(every, pending_review=True)
