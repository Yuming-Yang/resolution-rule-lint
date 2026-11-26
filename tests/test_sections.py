from rrlint.sections import split_sections, terms_region, terms_sections

# Synthetic terms written for these tests, in the layout of a Kalshi filing.
KALSHI_LIKE = """Example Exchange
Attachments:
Appendix A - Contract Terms and Conditions
Example Exchange
APPENDIX A – CONTRACT TERMS AND CONDITIONS
Official Product Name: "Will the widget index be above <value> on <date>?"
Underlying: The Underlying is the widget index published by the
Example Bureau for <date>.
KalshiEX LLC
Source Agency: The Source Agency is the Example Bureau.
<date>: <date> refers to a calendar date.
Expiration time: The Expiration time shall be 10:00 AM ET.
"""

PMUS_LIKE = """Settlement Amount: $1.00 per Contract.
Underlying
The Underlying is the closing value of the Example Index.
Sources
• Primary Source: Example Data Co.
Payout Condition
Contracts pay out if the value is above the strike.
"""


def test_terms_region_starts_at_the_last_appendix_heading():
    start, _ = terms_region(KALSHI_LIKE)
    assert KALSHI_LIKE[start:].lstrip().startswith("Official Product Name")


def test_kalshi_like_fields():
    sections = {s.label: s for s in terms_sections(KALSHI_LIKE)}
    assert list(sections) == [
        "Official Product Name",
        "Underlying",
        "Source Agency",
        "<date>",
        "Expiration time",
    ]
    assert "KalshiEX LLC" not in sections["Underlying"].text
    assert sections["Source Agency"].text == "The Source Agency is the Example Bureau."


def test_spans_point_back_into_the_source():
    for s in terms_sections(KALSHI_LIKE):
        assert s.text.split()[0] in KALSHI_LIKE[s.start : s.end]


def test_polymarket_us_like_headings():
    labels = [s.label for s in split_sections(PMUS_LIKE)]
    assert labels == ["Settlement Amount", "Underlying", "Sources", "Payout Condition"]


def test_cover_letter_labels_are_not_fields():
    labels = [s.label for s in split_sections("Re: something\nDate: today\nUnderlying: x\n")]
    assert labels == ["Underlying"]


def test_prose_ending_in_a_colon_is_not_a_label():
    text = "Underlying: x\nThe specific action will read approximately: y\n"
    assert [s.label for s in split_sections(text)] == ["Underlying"]
