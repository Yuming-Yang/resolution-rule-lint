from pathlib import Path

from rrlint.cftc import (
    document_role,
    last_page,
    listing_url,
    parse_detail,
    parse_listing,
)

FIXTURES = Path(__file__).parent / "fixtures"


def read(name: str) -> str:
    return (FIXTURES / name).read_text()


def test_listing_url_filters_products_to_event_contracts():
    url = listing_url("products", "KEX", 3)
    assert url.endswith("TradingOrganizationProducts?Organization=KEX&Category=Event&page=3")
    assert "Category" not in listing_url("amendments", "KEX")
    assert "page" not in listing_url("amendments", "KEX", 0)


def test_parse_products_listing():
    rows = parse_listing(read("listing_products.html"), "products")
    assert [r.filing_id for r in rows] == [90001, 90002]
    first = rows[0]
    assert first.org == "KEX"
    assert first.title == "Will it snow more than <value> in Example City in <period>?"
    assert first.status == "Certified"
    assert first.date == "2026-11-23"
    assert first.subcategory == "Weather/Climate"
    assert first.n_documents == 2
    assert rows[1].subcategory is None
    assert rows[1].date == "2021-06-28"


def test_parse_amendments_listing_reads_receipt_date():
    (row,) = parse_listing(read("listing_amendments.html"), "amendments")
    assert row.filing_id == 91000
    assert row.title == 'Clarifying the "Example" Contract'
    assert row.receipt_date == "2026-11-20"
    assert row.date == "2026-11-21"
    assert row.category is None


def test_last_page():
    assert last_page(read("listing_products.html")) == 12
    assert last_page(read("listing_amendments.html")) == 0


def test_parse_detail():
    detail = parse_detail(read("detail.html"))
    assert detail.filing_id == 91000
    assert detail.fields["Organization"] == "QCEX"
    assert detail.fields["Official Receipt Date"] == "2026-11-20 00:00:00"
    roles = [document_role(d.title) for d in detail.documents]
    assert roles == ["confidential", "cover", "terms", "redline"]
    assert detail.documents[2].url == "https://www.cftc.gov/filings/ptc/ptc0003.pdf"


def test_listing_url_can_sort_by_title():
    url = listing_url("products", "KEX", 2, sort="title")
    assert "dir=ASC&col=ProductName" in url and url.endswith("page=2")
    assert "col=FilingDescription" in listing_url("amendments", "QCEX", sort="title")
