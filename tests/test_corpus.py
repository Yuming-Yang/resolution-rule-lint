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
