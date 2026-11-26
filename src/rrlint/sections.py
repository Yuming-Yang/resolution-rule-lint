"""Split contract terms into labelled sections.

Kalshi's Appendix A is a run of ``Label: text`` fields ("Underlying:",
"Source Agency:", "<period>:", "Payout Criterion:" ...). Polymarket US uses
stand-alone headings ("Underlying", "Payout Condition") as well as ``Label:``
lines. Each section keeps character offsets into the text it was cut from, so
any later extraction can point back at the source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Stand-alone heading lines seen in Polymarket US product certifications.
HEADINGS = (
    "Underlying",
    "Parameters",
    "Source",
    "Sources",
    "Source Agency",
    "Expiration Date and Time",
    "Last Trading Date and Time",
    "Settlement Date and Time",
    "Payout Condition",
    "Contract Terms",
    "Product Specifications",
)

_LABEL = re.compile(
    r"^[ \t]*(?P<label><[^<>\n]{1,40}>|[A-Z][A-Za-z/&()'\-]*(?: [A-Za-z/&()'\-]+){0,3}):[ \t]*",
    re.MULTILINE,
)
_HEADING = re.compile(
    r"^[ \t]*(?P<label>" + "|".join(re.escape(h) for h in HEADINGS) + r")[ \t]*$",
    re.MULTILINE,
)
_APPENDIX_A = re.compile(r"APPENDIX A\s*[–—-]\s*CONTRACT TERMS AND CONDITIONS")
_NOISE = re.compile(
    r"^\s*(KalshiEX LLC|QCX LLC(?: d/b/a Polymarket US)?|\d{1,3})\s*$", re.MULTILINE
)

# Labels that appear in cover letters and signature blocks, not in the terms.
_NOT_FIELDS = {"Re", "By", "Title", "Date", "Attachments", "Note", "Dear Sir or Madam"}
# A label never starts with these words; "The specific action will read: ..." is prose.
_NOT_LABEL_START = {"The", "This", "These", "If", "For", "In", "A", "An", "It", "When", "Each"}


@dataclass(frozen=True)
class Section:
    label: str
    text: str
    start: int
    end: int


def terms_region(text: str) -> tuple[int, int]:
    """Offsets of the contract terms within a filing's text.

    For Kalshi this is from the Appendix A heading (the last match, since the
    attachment list mentions it first) to the end. Otherwise the whole text.
    """
    matches = list(_APPENDIX_A.finditer(text))
    if matches:
        return matches[-1].end(), len(text)
    return 0, len(text)


def split_sections(text: str, start: int = 0, end: int | None = None) -> list[Section]:
    """Cut ``text[start:end]`` at each label or heading."""
    end = len(text) if end is None else end
    marks: list[tuple[int, int, str]] = []
    for pattern in (_LABEL, _HEADING):
        for m in pattern.finditer(text, start, end):
            label = m.group("label").strip()
            if label in _NOT_FIELDS or label.split()[0] in _NOT_LABEL_START:
                continue
            marks.append((m.start(), m.end(), label))
    marks.sort()
    sections: list[Section] = []
    for i, (_, body_start, label) in enumerate(marks):
        body_end = marks[i + 1][0] if i + 1 < len(marks) else end
        body = _NOISE.sub("", text[body_start:body_end]).strip()
        sections.append(Section(label=label, text=body, start=body_start, end=body_end))
    return sections


def terms_sections(text: str) -> list[Section]:
    start, end = terms_region(text)
    return split_sections(text, start, end)
