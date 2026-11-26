from types import SimpleNamespace

from rrlint.pdf import Segment, _page_segments, versions

RED = (0.75, 0.0, 0.0)
BLACK = (0.0, 0.0, 0.0)


def chars(text, x, top, color):
    out = []
    for ch in text:
        out.append(
            {
                "text": ch,
                "x0": x,
                "x1": x + 5,
                "top": top,
                "bottom": top + 12,
                "size": 12,
                "non_stroking_color": color,
            }
        )
        x += 5
    return out


def line(x0, x1, y):
    return {"x0": x0, "x1": x1, "top": y, "bottom": y, "stroking_color": RED}


def test_strike_is_deleted_and_underline_is_inserted():
    page = SimpleNamespace(
        chars=chars("is ", 0, 100, BLACK) + chars("old", 15, 100, RED) + chars("new", 30, 100, RED),
        lines=[line(15, 30, 105.6), line(30, 45, 110.6)],  # 0.47 and 0.88 of the glyph box
        rects=[],
    )
    segments = _page_segments(page)
    assert segments == [
        Segment("is ", "kept"),
        Segment("old", "deleted"),
        Segment("new", "inserted"),
    ]
    assert versions(segments) == ("is old", "is new")


def test_red_text_without_a_line_is_changed():
    page = SimpleNamespace(chars=chars("x", 0, 100, RED), lines=[], rects=[])
    assert _page_segments(page) == [Segment("x", "changed")]


def test_new_line_is_kept_between_rows():
    page = SimpleNamespace(
        chars=chars("ab", 0, 100, BLACK) + chars("cd", 0, 120, BLACK), lines=[], rects=[]
    )
    assert versions(_page_segments(page))[1] == "ab\ncd"


def test_check_redline_agrees_with_the_clean_version():
    from rrlint.pdf import check_redline

    segments = [
        Segment("The source is ", "kept"),
        Segment("the old bureau", "deleted"),
        Segment("the new agency", "inserted"),
        Segment(" for each month.", "kept"),
    ]
    good = check_redline(segments, "Cover letter. The source is the new agency for each month.")
    assert good.agrees and good.new_coverage == 1.0 and good.deleted_words == 3
    swapped = [
        Segment(s.text, {"deleted": "inserted", "inserted": "deleted"}.get(s.status, s.status))
        for s in segments
    ]
    bad = check_redline(swapped, "The source is the new agency for each month.")
    assert not bad.agrees
