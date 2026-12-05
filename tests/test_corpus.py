from collections import Counter

from rrlint.cftc import ListingRow
from rrlint.corpus import DocumentRecord, merge_documents, read_jsonl, stratified_sample, stratum


def rows():
    out = []
    i = 0
    for sub, year, count in [("Sports", "2026", 60), ("Weather", "2025", 30), ("Rare", "2021", 2)]:
        for _ in range(count):
            i += 1
            out.append(
                ListingRow(
                    filing_id=i,
                    kind="products",
                    org="KEX",
                    title=f"t{i}",
                    status="Certified",
                    date=f"{year}-01-01",
                    subcategory=sub,
                )
            )
    return out


def test_sample_has_exact_size_and_covers_every_stratum():
    data = rows()
    chosen = stratified_sample(data, 20, seed=1)
    assert len(chosen) == 20 == len(set(chosen))
    by_id = {r.filing_id: r for r in data}
    counts = Counter(stratum(by_id[i]) for i in chosen)
    assert set(counts) == {("Sports", "2026"), ("Weather", "2025"), ("Rare", "2021")}
    assert counts[("Sports", "2026")] > counts[("Weather", "2025")] > counts[("Rare", "2021")]


def test_sample_is_reproducible_and_seed_dependent():
    data = rows()
    assert stratified_sample(data, 20, seed=1) == stratified_sample(list(reversed(data)), 20, 1)
    assert stratified_sample(data, 20, seed=1) != stratified_sample(data, 20, seed=2)


def test_sample_larger_than_population_returns_everything():
    data = rows()[:5]
    assert stratified_sample(data, 50) == [1, 2, 3, 4, 5]


def test_merge_documents_is_keyed_by_url(tmp_path):
    path = tmp_path / "documents.jsonl"
    rec = DocumentRecord(1, "products", "KEX", "T", "https://x/1.pdf", "terms", "ab", 10)
    merge_documents(path, [rec])
    merge_documents(
        path,
        [rec, DocumentRecord(1, "products", "KEX", "R", "https://x/2.pdf", "redline", "cd", 5)],
    )
    assert [r["url"] for r in read_jsonl(path)] == ["https://x/1.pdf", "https://x/2.pdf"]


def recorded_filing(tmp_path, monkeypatch):
    """A cache holding the recorded detail page and two documents; the network is off."""
    import hashlib
    import json
    from dataclasses import asdict
    from pathlib import Path

    from rrlint.cftc import detail_url
    from rrlint.corpus import fetch_filing
    from rrlint.http import Fetcher

    def offline(*args, **kwargs):
        raise AssertionError("tests must not use the network")

    monkeypatch.setattr("urllib.request.urlopen", offline)
    cache = tmp_path / "cache"
    fetcher = Fetcher(cache, transport=offline)
    pages = {
        detail_url("products", 91000): (Path(__file__).parent / "fixtures" / "detail.html"),
        "https://www.cftc.gov/filings/ptc/ptc0003.pdf": b"%PDF terms",
        "https://www.cftc.gov/filings/ptc/ptc0004.pdf": b"%PDF redline",
    }
    for url, body in pages.items():
        path = fetcher.path_for(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body.read_bytes() if isinstance(body, Path) else body)
    records = fetch_filing(fetcher, "products", "QCEX", 91000)
    assert [r.sha256 for r in records] == [
        hashlib.sha256(b"%PDF terms").hexdigest(),
        hashlib.sha256(b"%PDF redline").hexdigest(),
    ]
    data = tmp_path / "data"
    data.mkdir()
    rows = [asdict(r) for r in records]
    documents = data / "documents.jsonl"
    documents.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    args = ["corpus", "fetch", "--recorded", "--data", str(data), "--cache", str(cache)]
    return args, documents, rows


def test_fetch_recorded_passes_when_hashes_match(tmp_path, monkeypatch, capsys):
    from rrlint.cli import main

    args, documents, rows = recorded_filing(tmp_path, monkeypatch)
    before = documents.read_text()
    assert main(args) == 0
    assert documents.read_text() == before
    assert "error" not in capsys.readouterr().err


def test_fetch_recorded_fails_on_a_changed_document(tmp_path, monkeypatch, capsys):
    import json

    from rrlint.cli import main

    args, documents, rows = recorded_filing(tmp_path, monkeypatch)
    rows[1]["sha256"] = "0" * 64
    documents.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    before = documents.read_text()
    assert main(args) == 1
    err = capsys.readouterr().err
    assert "ptc0004.pdf: sha256" in err and "0" * 64 in err
    assert "error: 1 documents differ" in err
    assert documents.read_text() == before  # the committed hash is kept


def test_fetch_recorded_fails_when_a_document_is_no_longer_listed(tmp_path, monkeypatch, capsys):
    import json

    from rrlint.cli import main

    args, documents, rows = recorded_filing(tmp_path, monkeypatch)
    rows.append({**rows[0], "url": "https://www.cftc.gov/filings/ptc/gone.pdf"})
    documents.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    assert main(args) == 1
    assert "gone.pdf: in documents.jsonl but not on the filing page" in capsys.readouterr().err
