"""Build the filing index, draw the stratified sample and download documents.

What is committed (DECISIONS.md, D1 and D7):

- ``data/index/<org>-<kind>.jsonl``: one row per listing entry, metadata only.
- ``data/sample.json``: the filing IDs chosen for download.
- ``data/documents.jsonl``: one row per downloaded document, with its URL and
  SHA-256, so anyone can re-download and check they have the same file.

PDFs and their text stay in the git-ignored cache.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from rrlint.cftc import (
    ListingRow,
    detail_url,
    document_role,
    last_page,
    listing_url,
    parse_detail,
    parse_listing,
)
from rrlint.http import Fetcher

DATA = Path("data")
KINDS = ("products", "amendments")
# D7: about 400 filings in total.
SAMPLE_SIZES = {
    ("KEX", "products"): 280,
    ("QCEX", "products"): 80,
    ("KEX", "amendments"): 30,
    ("QCEX", "amendments"): 10,
}
DOWNLOAD_ROLES = ("terms", "redline")


def index_path(org: str, kind: str, data: Path = DATA) -> Path:
    return data / "index" / f"{org.lower()}-{kind}.jsonl"


def read_listing(
    fetcher: Fetcher,
    org: str,
    kind: str,
    sort: str | None,
    log: Callable[[str], None] = lambda _: None,
) -> list[ListingRow]:
    """Every row of every page of one listing, in page order, duplicates kept."""
    first = fetcher.get(listing_url(kind, org, sort=sort)).decode("utf-8", "replace")
    pages = last_page(first)
    rows = parse_listing(first, kind)
    for page in range(1, pages + 1):
        html = fetcher.get(listing_url(kind, org, page, sort=sort)).decode("utf-8", "replace")
        rows.extend(parse_listing(html, kind))
        log(f"{org} {kind} ({sort or 'date'}): page {page}/{pages}, {len(rows)} rows")
    return rows


def build_index(
    fetcher: Fetcher, org: str, kind: str, log: Callable[[str], None] = lambda _: None
) -> list[ListingRow]:
    """Index one listing: the union of a title-sorted and a date-sorted read.

    The date-sorted listing repeats and skips rows at page boundaries (see
    ``cftc.SORT_COLUMNS``); the title-sorted one does not in practice. Reading
    both and taking the union is cheap insurance.
    """
    rows = read_listing(fetcher, org, kind, "title", log) + read_listing(
        fetcher, org, kind, None, log
    )
    unique = {row.filing_id: row for row in rows}
    return sorted(unique.values(), key=lambda r: r.filing_id)


def write_jsonl(path: Path, records: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def load_index(org: str, kind: str, data: Path = DATA) -> list[ListingRow]:
    return [ListingRow(**r) for r in read_jsonl(index_path(org, kind, data))]


def stratum(row: ListingRow) -> tuple[str, str]:
    year = (row.date or "unknown")[:4]
    return (row.subcategory or "none", year)


def _rank(seed: int, filing_id: int) -> str:
    return hashlib.sha256(f"{seed}:{filing_id}".encode()).hexdigest()


def stratified_sample(rows: list[ListingRow], n: int, seed: int = 0) -> list[int]:
    """Pick ``n`` filing IDs, proportional to stratum size, at least one per stratum.

    Within a stratum, filings are ordered by a hash of the seed and ID, so the
    sample is reproducible and does not depend on listing order.
    """
    if n >= len(rows):
        return sorted(r.filing_id for r in rows)
    groups: dict[tuple[str, str], list[ListingRow]] = defaultdict(list)
    for row in rows:
        groups[stratum(row)].append(row)
    quotas = {k: max(1, math.floor(n * len(v) / len(rows))) for k, v in groups.items()}
    # Hand out what is left (or take back the excess) by largest remainder.
    order = sorted(groups, key=lambda k: -((n * len(groups[k]) / len(rows)) % 1))
    i = 0
    while sum(quotas.values()) < n:
        key = order[i % len(order)]
        if quotas[key] < len(groups[key]):
            quotas[key] += 1
        i += 1
    while sum(quotas.values()) > n:
        key = max(quotas, key=lambda k: quotas[k])
        quotas[key] -= 1
    chosen: list[int] = []
    for key, members in groups.items():
        members = sorted(members, key=lambda r: _rank(seed, r.filing_id))
        chosen.extend(r.filing_id for r in members[: quotas[key]])
    return sorted(chosen)


@dataclass(frozen=True)
class DocumentRecord:
    filing_id: int
    kind: str
    org: str
    title: str
    url: str
    role: str
    sha256: str
    size: int


class MissingCacheError(RuntimeError):
    """A filing document is not in the local cache and could not be downloaded."""

    def __init__(self, url: str, cache_dir: Path, cause: BaseException | None = None) -> None:
        self.url = url
        self.cache_dir = cache_dir
        reason = f" and could not be downloaded ({cause})" if cause else ""
        super().__init__(
            f"the local CFTC cache ({cache_dir}) has no copy of {url}{reason}. "
            "Run `rrlint corpus fetch --recorded` first: it downloads every filing in "
            "data/documents.jsonl (about 880 requests, at least 30 minutes)."
        )


class UnreadablePdfError(RuntimeError):
    """A PDF on disk that the PDF libraries reject: empty, truncated or not a PDF at all."""

    def __init__(self, path: Path, cause: BaseException) -> None:
        self.path = Path(path)
        # pdfplumber wraps the pdfminer error it caught; name that one.
        inner = cause.args[0] if cause.args and isinstance(cause.args[0], BaseException) else cause
        detail = " ".join(f"{type(inner).__name__}: {inner}".split())
        super().__init__(f"{path} is not a readable PDF ({detail}).")


def local_pdf(fetcher: Fetcher, url: str) -> Path:
    """Path of a document that must already be in the cache."""
    if not fetcher.is_cached(url):
        raise MissingCacheError(url, fetcher.cache_dir)
    return fetcher.path_for(url)


def cached_pdf(fetcher: Fetcher, url: str) -> Path:
    """Path of a document in the cache (downloading it if needed)."""
    if not fetcher.is_cached(url):
        try:
            fetcher.get(url)
        except OSError as exc:  # URLError, timeouts, refused connections
            raise MissingCacheError(url, fetcher.cache_dir, exc) from exc
    return fetcher.path_for(url)


def fetch_filing(fetcher: Fetcher, kind: str, org: str, filing_id: int) -> list[DocumentRecord]:
    """Download the terms and redline documents of one filing."""
    html = fetcher.get(detail_url(kind, filing_id)).decode("utf-8", "replace")
    detail = parse_detail(html)
    records = []
    for doc in detail.documents:
        role = document_role(doc.title)
        if role not in DOWNLOAD_ROLES:
            continue
        body = fetcher.get(doc.url)
        records.append(
            DocumentRecord(
                filing_id=filing_id,
                kind=kind,
                org=org,
                title=doc.title,
                url=doc.url,
                role=role,
                sha256=hashlib.sha256(body).hexdigest(),
                size=len(body),
            )
        )
    return records


def merge_documents(path: Path, new: Iterable[DocumentRecord]) -> list[dict]:
    """Add records to ``documents.jsonl``, keyed by URL, sorted for stable diffs."""
    merged = {r["url"]: r for r in read_jsonl(path)}
    for record in new:
        merged[record.url] = asdict(record)
    rows = sorted(merged.values(), key=lambda r: (r["org"], r["filing_id"], r["url"]))
    write_jsonl(path, rows)
    return rows


def check_recorded(
    records: Iterable[DocumentRecord], recorded: Iterable[dict]
) -> tuple[list[DocumentRecord], list[str]]:
    """Compare one filing's downloads with its rows in the committed ``documents.jsonl``.

    Returns the records that match (or are not recorded) and one problem per
    document whose SHA-256 differs or that the filing page no longer lists.
    """
    expected = {r["url"]: r["sha256"] for r in recorded}
    ok, problems = [], []
    seen = set()
    for record in records:
        seen.add(record.url)
        want = expected.get(record.url)
        if want is not None and record.sha256 != want:
            problems.append(f"{record.url}: sha256 {record.sha256}, documents.jsonl has {want}")
        else:
            ok.append(record)
    problems.extend(
        f"{url}: in documents.jsonl but not on the filing page"
        for url in expected
        if url not in seen
    )
    return ok, problems


def cached_text(fetcher: Fetcher, url: str) -> str:
    """Text of a downloaded PDF, extracted once and kept next to it in the cache."""
    from rrlint.pdf import pdf_text

    pdf_path = cached_pdf(fetcher, url)
    text_path = pdf_path.with_suffix(".txt")
    if not text_path.exists():
        text_path.write_text(pdf_text(pdf_path))
    return text_path.read_text()
