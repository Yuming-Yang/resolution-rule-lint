"""Parse CFTC Industry Filings listing and detail pages.

Two listings are used (SPEC, Corpus):

- ``products``: DCM product self-certifications (Regulation 40.2), filtered to
  ``Category=Event``.
- ``amendments``: DCM product terms and conditions amendments (Regulation 40.6).

Both accept GET filters and show 50 rows per page. Each row links to a detail
page that lists the filing's PDF documents.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin

BASE = "https://www.cftc.gov"
LISTING_PATHS = {
    "products": "/IndustryOversight/IndustryFilings/TradingOrganizationProducts",
    "amendments": "/IndustryOversight/IndustryFilings/PTCDCMRules",
}
ORGS = {"KEX": "Kalshi", "QCEX": "Polymarket US"}


# Sorting by title instead of the default (date, descending) keeps page order
# stable: many filings share a date, and ties are not ordered consistently from
# one page request to the next, which repeats some rows and skips others.
SORT_COLUMNS = {"products": "ProductName", "amendments": "FilingDescription"}


def listing_url(kind: str, org: str, page: int = 0, sort: str | None = None) -> str:
    params: dict[str, str | int] = {"Organization": org}
    if kind == "products":
        params["Category"] = "Event"
    if sort == "title":
        params["dir"] = "ASC"
        params["col"] = SORT_COLUMNS[kind]
    if page:
        params["page"] = page
    return f"{BASE}{LISTING_PATHS[kind]}?{urlencode(params)}"


def detail_url(kind: str, filing_id: int) -> str:
    return f"{BASE}{LISTING_PATHS[kind]}/{filing_id}"


class _Tables(HTMLParser):
    """Collect table rows as lists of (text, [hrefs]) cells, and all hrefs."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[tuple[str, list[str]]]] = []
        self.paragraphs: list[str] = []
        self.hrefs: list[str] = []
        self._row: list[tuple[str, list[str]]] | None = None
        self._cell: list[str] | None = None
        self._cell_links: list[str] = []
        self._para: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell, self._cell_links = [], []
        elif tag == "p":
            self._para = []
        elif tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)
                if self._cell is not None:
                    self._cell_links.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append((_clean("".join(self._cell)), self._cell_links))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None
        elif tag == "p" and self._para is not None:
            self.paragraphs.append(_clean("".join(self._para)))
            self._para = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)
        if self._para is not None:
            self._para.append(data)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _iso_date(text: str) -> str | None:
    text = text.strip()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


@dataclass(frozen=True)
class ListingRow:
    filing_id: int
    kind: str
    org: str
    title: str
    status: str
    date: str | None
    receipt_date: str | None = None
    product_type: str | None = None
    category: str | None = None
    subcategory: str | None = None
    n_documents: int | None = None

    def to_dict(self) -> dict:
        return asdict(self)


_HEADER_KEYS = {
    "Organization": "org",
    "Product Name": "title",
    "Filing Description": "title",
    "Type": "product_type",
    "Status": "status",
    "Date": "date",
    "Receipt Date": "receipt_date",
    "Category": "category",
    "Subcategory": "subcategory",
    "Documents": "documents",
}


def parse_listing(html: str, kind: str) -> list[ListingRow]:
    """Parse one listing page into rows. Columns are matched by header name."""
    parser = _Tables()
    parser.feed(html)
    header: list[str] | None = None
    rows: list[ListingRow] = []
    for cells in parser.rows:
        texts = [text for text, _ in cells]
        if header is None:
            if "Organization" in texts and "Status" in texts:
                header = [_HEADER_KEYS.get(t, "") for t in texts]
            continue
        if len(cells) != len(header):
            continue
        record = dict(zip(header, cells, strict=True))

        def text(key: str, record: dict = record) -> str | None:
            return record[key][0] or None if key in record else None

        links = record["documents"][1] if "documents" in record else []
        ids = [m.group(1) for h in links if (m := re.search(r"/(\d+)$", h))]
        if not ids:
            continue
        docs = text("documents") or ""
        rows.append(
            ListingRow(
                filing_id=int(ids[0]),
                kind=kind,
                org=text("org") or "",
                title=text("title") or "",
                status=text("status") or "",
                date=_iso_date(text("date") or ""),
                receipt_date=_iso_date(text("receipt_date") or ""),
                product_type=text("product_type"),
                category=text("category"),
                subcategory=text("subcategory"),
                n_documents=int(docs) if docs.isdigit() else None,
            )
        )
    return rows


def last_page(html: str) -> int:
    """Highest ``page=`` number linked from a listing page (0 if there is one page)."""
    pages = [int(p) for p in re.findall(r"[?&](?:amp;)?page=(\d+)", html)]
    return max(pages, default=0)


@dataclass(frozen=True)
class DocumentLink:
    title: str
    url: str


@dataclass
class Detail:
    filing_id: int
    fields: dict[str, str] = field(default_factory=dict)
    documents: list[DocumentLink] = field(default_factory=list)


def parse_detail(html: str) -> Detail:
    """Parse a filing detail page: its ``Label: value`` fields and document links."""
    parser = _Tables()
    parser.feed(html)
    heading = re.search(r"filac-heading\">[^<]*:\s*(\d+)", html)
    filing_id = int(heading.group(1)) if heading else -1
    fields: dict[str, str] = {}
    for para in parser.paragraphs:
        label, sep, value = para.partition(":")
        if sep and label and len(label) < 40:
            fields[label.strip()] = value.strip()
    documents = [
        DocumentLink(title=text, url=urljoin(BASE, links[0]))
        for row in parser.rows
        for text, links in row
        if links and re.search(r"/filings/.+\.pdf$", links[0], re.IGNORECASE)
    ]
    return Detail(filing_id=filing_id, fields=fields, documents=documents)


def document_role(title: str) -> str:
    """Classify a filing document by its link title.

    ``confidential`` and ``cover`` documents are not downloaded: the former are
    FOIA requests, the latter restate the submission.
    """
    t = title.lower()
    if "confidential" in t:
        return "confidential"
    if "redline" in t:
        return "redline"
    if "cover letter" in t:
        return "cover"
    return "terms"
