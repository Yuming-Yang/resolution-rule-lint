"""The offline revision demo in examples/revision-demo."""

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from rrlint.diff import diff
from rrlint.extract import extract

DEMO = Path(__file__).parent.parent / "examples" / "revision-demo"

_spec = importlib.util.spec_from_file_location("revision_demo_build", DEMO / "build.py")
build = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = build
_spec.loader.exec_module(build)

TEXT_A = (DEMO / "first-release.txt").read_text()
TEXT_B = (DEMO / "latest-before-expiry.txt").read_text()
A, B = extract(TEXT_A), extract(TEXT_B)


def outcomes(hours=-24, value=51, cutoff=0, source="all", zone="utc"):
    records = build.stream(hours, value, source, zone)
    return build.resolve(A, records, cutoff), build.resolve(B, records, cutoff)


def test_the_terms_extract_as_the_demo_describes():
    assert A.revisions.value == "first_release"
    assert B.revisions.value == "latest_before_expiration"
    for spec in (A, B):
        assert spec.comparator.value == [">"]
        assert spec.source_primary.value == "northfield statistics office"
        assert spec.timezone.value == ["UTC"]
        assert spec.window_inclusive.value == "not_stated"
        assert build.unsupported(spec) is None


def test_the_only_material_difference_is_the_revision_policy():
    result = diff(TEXT_A, TEXT_B)
    assert result.verdict == "materially_different"
    assert [d.field for d in result.differences] == ["revisions"]
    assert result.undetermined == []


def test_revision_across_the_strike_before_expiry_splits_the_contracts():
    a, b = outcomes()
    assert (a["outcome"], a["selected"]) == ("No", ["first"])
    assert (b["outcome"], b["selected"]) == ("Yes", ["revision"])
    assert a["records"]["revision"][0] == "not used"
    assert b["records"]["revision"][0] == "selected"
    assert build.compare(a, b, "x")["relation"] == "diverge"


def test_revision_after_expiry_is_ignored_by_both():
    a, b = outcomes(hours=12)
    assert a["outcome"] == b["outcome"] == "No"
    assert a["selected"] == b["selected"] == ["first"]
    assert "after the cutoff" in b["records"]["revision"][1]
    assert build.compare(a, b, "x")["relation"] == "agree"


def test_moving_the_cutoff_before_the_revision_also_ignores_it():
    a, b = outcomes(hours=-12, cutoff=-18)
    assert (a["outcome"], b["outcome"]) == ("No", "No")
    assert b["selected"] == ["first"]


def test_a_value_equal_to_the_strike_is_not_above_it():
    a, b = outcomes(value=50)
    assert (a["outcome"], b["outcome"]) == ("No", "No")
    assert b["selected"] == ["revision"]
    assert "equal to the strike" in b["reason"]


def test_a_revision_at_the_cutoff_instant_is_unknown_when_the_boundary_is_not_stated():
    a, b = outcomes(hours=0)
    assert a["outcome"] == "No"
    assert b["outcome"] == "Unknown"
    assert "boundary" in b["reason"]
    assert build.compare(a, b, "x")["relation"] == "unknown"


def test_a_revision_with_no_source_is_unknown_only_where_it_matters():
    a, b = outcomes(source="revision_unnamed")
    assert (a["outcome"], b["outcome"]) == ("No", "Unknown")
    # Both readings give No when the unnamed revision stays below the strike.
    _, b = outcomes(value=48, source="revision_unnamed")
    assert b["outcome"] == "No"
    assert "every reading" in b["reason"]


def test_no_record_from_the_named_source_is_unknown_for_both():
    a, b = outcomes(source="none")
    assert a["outcome"] == b["outcome"] == "Unknown"
    assert "no usable figure" in a["reason"]


@pytest.mark.parametrize(
    ("hours", "expected"),
    [
        (-6, "Unknown"),  # 22:00 to 24:00 UTC window straddles the cutoff
        (-12, "Unknown"),  # UTC-12 would put it exactly at the cutoff
        (-18, "Yes"),  # before the cutoff in every zone
        (12, "Unknown"),  # UTC+14 would put it before the cutoff
        (18, "No"),  # after the cutoff in every zone
    ],
)
def test_a_timestamp_with_no_zone_is_unknown_when_it_can_straddle_the_cutoff(hours, expected):
    a, b = outcomes(hours=hours, zone="none")
    assert a["outcome"] == "No"
    assert b["outcome"] == expected


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (TEXT_A.replace("as first published by", "according to"), "revisions = not stated"),
        (TEXT_A.replace("as first published by", "in the final estimate of"), "revisions = final"),
        (TEXT_A.replace("is above 5", "is close to 5"), "comparator"),
        (TEXT_A.replace("The resolution source is", "Data may come from"), "no named source"),
    ],
)
def test_unsupported_extractions_resolve_to_unknown(text, reason):
    result = build.resolve(extract(text), build.stream(-24, 51), 0)
    assert result["outcome"] == "Unknown"
    assert reason in result["reason"]
    assert result["selected"] == []


def test_a_record_from_another_source_is_not_used():
    records = [
        build.Record("first", "first release", -96, 49),
        build.Record("revision", "revision", -24, 51, source="Southport Ledger"),
    ]
    b = build.resolve(B, records, 0)
    assert (b["outcome"], b["selected"]) == ("No", ["first"])


def test_payload_carries_the_extraction_and_diff_output_unchanged():
    data = build.payload()
    assert data["diff"] == diff(TEXT_A, TEXT_B).to_dict()
    for contract, text in zip(data["contracts"], (TEXT_A, TEXT_B), strict=True):
        spec = extract(text)
        assert contract["spec"] == spec.to_dict()
        assert "".join(s["text"] for s in contract["segments"]) == text
        for f in contract["fields"]:
            field = spec.get(f["name"])
            assert f["pattern"] == field.pattern
            if field.span:
                marked = "".join(
                    s["text"] for s in contract["segments"] if f["name"] in s["fields"]
                )
                assert marked == text[field.span.start : field.span.end]


def test_every_state_the_page_can_show_matches_the_resolver():
    data = build.payload()
    states = list(build.states())
    assert len(data["index"]) == len(states)
    for i, (hours, value, cutoff, source, (zone, _)) in zip(data["index"], states, strict=True):
        entry = data["results"][i]
        a, b = outcomes(hours, value, cutoff, source, zone)
        assert (entry["a"], entry["b"]) == (a, b)
    relations = {r["relation"] for r in data["results"]}
    assert relations == {"diverge", "agree", "unknown"}


def test_presets_cover_the_named_cases():
    data = build.payload()
    sizes = [
        len(data["controls"][k]) for k in ("hours", "values", "cutoff_hours", "sources", "zones")
    ]
    got = {}
    for preset in data["presets"]:
        i = 0
        for v, n in zip(preset["state"], sizes, strict=True):
            i = i * n + v
        r = data["results"][data["index"][i]]
        got[preset["label"]] = (r["a"]["outcome"], r["b"]["outcome"])
    assert got == {
        "Revised before expiry": ("No", "Yes"),
        "Revised after expiry": ("No", "No"),
        "Revised to exactly 5": ("No", "No"),
        "Revised at the cutoff instant": ("No", "Unknown"),
        "Revision names no source": ("No", "Unknown"),
        "No record names the source": ("Unknown", "Unknown"),
        "Time zone missing near the cutoff": ("No", "Unknown"),
    }


def test_committed_page_is_current_and_self_contained(tmp_path):
    out = tmp_path / "index.html"
    assert build.main(["--out", str(out)]) == 0
    html = out.read_text()
    assert html == (DEMO / "index.html").read_text(), "rerun examples/revision-demo/build.py"
    assert not re.search(r"https?://|<link\b|<img\b|<iframe\b|\bsrc=|@import|url\(", html)
    assert not re.search(r"\bfetch\(|XMLHttpRequest|WebSocket|sendBeacon|localStorage", html)
    blob = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
    assert json.loads(blob.group(1))["assumptions"]
