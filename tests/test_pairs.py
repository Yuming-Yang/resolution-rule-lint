from rrlint.cftc import ListingRow
from rrlint.pairs import topic_table, topics_of


def row(i, title):
    return ListingRow(
        filing_id=i, kind="products", org="X", title=title, status="Certified", date="2026-01-01"
    )


def test_topics_of_matches_both_naming_styles():
    assert topics_of("Will the high temperature in <city> be above <value>?") == ["temperature"]
    assert "sp500" in topics_of("USA500 Market Hours Index Value Contracts")
    assert "sp500" in topics_of("Will the S&P 500 close above <value>?")
    assert topics_of("Unrelated contract") == []


def test_topic_table_puts_two_sided_topics_first():
    table = topic_table(
        [row(1, "Snowfall in <city>"), row(2, "Bitcoin price")], [row(3, "Snowfall Contracts")]
    )
    assert table[0] == ("snowfall", 1, 1)
    assert ("bitcoin", 1, 0) in table
