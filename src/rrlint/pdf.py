"""Text and redline extraction from filing PDFs.

Kalshi's redline PDFs mark changed text in red. Deleted text has a red line
drawn through the middle of the characters; inserted text has a red line under
them. Plain text extraction loses that distinction (it prints "federal
debtTotal Public Debt"), so :func:`redline` reads character colours and line
geometry instead.
"""

from __future__ import annotations

import difflib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pdfplumber
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException
from pypdf import PdfReader
from pypdf.errors import ParseError, PdfReadError

from rrlint.corpus import UnreadablePdfError

Status = Literal["kept", "inserted", "deleted", "changed"]

# Where a rule crosses the glyph box, as a fraction of its height from the top.
# Measured on filing 61368: strike-through at about 0.47, underline at about 0.88.
STRIKE_BAND = (0.3, 0.7)


def pdf_text(path: Path) -> str:
    """Plain text of every page, pages separated by a form feed.

    pypdf is used here because it is several times faster than pdfplumber on
    long filings; pdfplumber is kept for redlines, which need glyph geometry.
    """
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    try:
        reader = PdfReader(path)
        return "\n\f\n".join(page.extract_text() or "" for page in reader.pages)
    except (PdfReadError, ParseError) as exc:
        raise UnreadablePdfError(path, exc) from exc


def _rgb(color: object) -> tuple[float, float, float] | None:
    if isinstance(color, tuple | list) and len(color) == 3:
        return tuple(float(x) for x in color)  # type: ignore[return-value]
    if isinstance(color, tuple | list) and len(color) == 1:
        g = float(color[0])
        return (g, g, g)
    return None


def _is_change_colour(color: object) -> bool:
    """Coloured text that marks a change: red, purple or blue, not grey and not green.

    Kalshi's letterhead is green, so green is excluded.
    """
    rgb = _rgb(color)
    if rgb is None:
        return False
    r, g, b = rgb
    return max(rgb) - min(rgb) > 0.3 and not (g > r and g > b)


def _is_ink(color: object) -> bool:
    """A rule drawn in a visible colour (not white page backgrounds)."""
    rgb = _rgb(color)
    return rgb is not None and min(rgb) < 0.9


@dataclass(frozen=True)
class Segment:
    text: str
    status: Status


def _classify(char: dict, rules: list[dict]) -> Status:
    coloured = _is_change_colour(char.get("non_stroking_color"))
    centre = (char["x0"] + char["x1"]) / 2
    height = char["bottom"] - char["top"]
    for rule in rules:
        if not rule["x0"] - 0.5 <= centre <= rule["x1"] + 0.5:
            continue
        y = (rule["top"] + rule["bottom"]) / 2
        if not char["top"] <= y <= char["bottom"] + 2:
            continue
        fraction = (y - char["top"]) / height if height else 1.0
        if STRIKE_BAND[0] <= fraction < STRIKE_BAND[1]:
            return "deleted"
        if fraction >= STRIKE_BAND[1] and coloured:
            return "inserted"
    return "changed" if coloured else "kept"


def _rules(page) -> list[dict]:
    """Horizontal strokes and hairline rectangles that could be strikes or underlines."""
    out = [ln for ln in page.lines if abs(ln["bottom"] - ln["top"]) < 2]
    for rect in page.rects:
        if rect["bottom"] - rect["top"] < 2 and (
            _is_ink(rect.get("non_stroking_color")) or _is_ink(rect.get("stroking_color"))
        ):
            out.append(rect)
    return [
        r for r in out if _is_ink(r.get("stroking_color")) or _is_ink(r.get("non_stroking_color"))
    ]


def _page_segments(page) -> list[Segment]:
    rules = _rules(page)
    chars = sorted(page.chars, key=lambda c: (round(c["top"]), c["x0"]))
    segments: list[Segment] = []
    prev = None
    for char in chars:
        status = _classify(char, rules)
        text = char["text"]
        if prev is not None:
            if abs(char["top"] - prev["top"]) > 2:
                text = "\n" + text
            elif (
                char["x0"] - prev["x1"] > 0.2 * char["size"] and text != " " and prev["text"] != " "
            ):
                text = " " + text
        prev = char
        if segments and segments[-1].status == status:
            segments[-1] = Segment(segments[-1].text + text, status)
        else:
            segments.append(Segment(text, status))
    return segments


def redline(path: Path) -> list[Segment]:
    """Segments of a redline PDF in reading order, tagged kept, inserted, deleted or changed.

    ``changed`` is coloured text with no line through or under it. Some
    redlines mark insertions by colour alone, so :func:`versions` treats it as
    new text.
    """
    try:
        with pdfplumber.open(path) as pdf:
            out: list[Segment] = []
            for i, page in enumerate(pdf.pages):
                if i:
                    out.append(Segment("\n\f\n", "kept"))
                out.extend(_page_segments(page))
            return out
    except (PdfminerException, MalformedPDFException) as exc:
        raise UnreadablePdfError(path, exc) from exc


def versions(segments: list[Segment]) -> tuple[str, str]:
    """The old and new text implied by a redline: old drops insertions, new drops deletions."""
    old = "".join(s.text for s in segments if s.status in ("kept", "deleted"))
    new = "".join(s.text for s in segments if s.status in ("kept", "inserted", "changed"))
    return old, new


def _words(text: str) -> list[str]:
    """Normalized words: page furniture dropped, line-break hyphens joined, punctuation removed."""
    text = re.sub(r"^\s*(KalshiEX LLC|\d{1,3})\s*$", " ", text, flags=re.MULTILINE)
    text = re.sub(r"-\s*\n\s*", "", text.replace("\f", " "))
    words = (re.sub(r"[^\w<>$%.]", "", w).strip(".").lower() for w in text.split())
    return [w for w in words if w]


def coverage(part: str, whole: str) -> float:
    """Share of ``part``'s words that appear, in order, in ``whole``."""
    a, b = _words(part), _words(whole)
    if not a:
        return 1.0
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sum(block.size for block in matcher.get_matching_blocks()) / len(a)


@dataclass(frozen=True)
class RedlineCheck:
    new_coverage: float
    old_coverage: float
    deleted_words: int
    inserted_words: int

    @property
    def agrees(self) -> bool:
        """The redline's new version is the clean filing, and deletions are not in it."""
        if self.new_coverage < 0.98:
            return False
        return self.deleted_words == 0 or self.old_coverage < self.new_coverage


def check_redline(segments: list[Segment], clean_text: str) -> RedlineCheck:
    """Compare a redline with the clean terms filed alongside it.

    Words split across a line break (``debt-to-the-pe`` / ``nny``) count as
    misses in both directions, so coverage below 1.0 is expected.
    """
    old, new = versions(segments)
    return RedlineCheck(
        new_coverage=coverage(new, clean_text),
        old_coverage=coverage(old, clean_text),
        deleted_words=sum(len(_words(s.text)) for s in segments if s.status == "deleted"),
        inserted_words=sum(
            len(_words(s.text)) for s in segments if s.status in ("inserted", "changed")
        ),
    )
