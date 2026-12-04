from pathlib import Path

from rrlint.cli import main
from rrlint.corpus import read_jsonl
from rrlint.review import (
    FORMAT,
    LABEL_FILES,
    build_items,
    cue_excerpts,
    locate,
    payload,
    render_html,
)

ROOT = Path(__file__).parent.parent

# Synthetic filing text written for these tests; a form feed separates pages.
RULE = """KalshiEX LLC
Re: certification of a synthetic contract
\f
APPENDIX A – CONTRACT TERMS AND CONDITIONS
Official Product Name: "Will the widget index be <above/below> <value> on <date>?"
Underlying: The Underlying for this Contract is the widget index for <date>. Revisions to the
Underlying made after Expiration will not be accounted for.
Source Agency: The Source Agency is the Example Bureau of Statistics.
\f
Payout Criterion: The Payout Criterion for the Contract encompasses the Expiration Values
that the widget index is <above/below> <value> before 10:00 AM ET on <date>.
Contingencies: If the subject dies, Kalshi may settle at the last traded price.
"""


def texts(ref: str) -> str:
    return RULE


def test_items_cover_every_label_row_with_the_draft_values():
    items = build_items(ROOT, texts)
    by_section = {}
    for it in items:
        by_section.setdefault(it["section"], []).append(it)
    gold = [r for r in read_jsonl(ROOT / "eval/gold/labels.jsonl") if r["split"] == "test"]
    assert len(by_section["gold"]) == len(gold) == 29
    assert len(by_section["disputes"]) == len(read_jsonl(ROOT / "eval/disputes/cases.jsonl"))
    assert len(by_section["pairs"]) == len(read_jsonl(ROOT / "eval/pairs/labels.jsonl"))
    assert len(by_section["false_alarms"]) == 50
    assert len(by_section["readme"]) == 5
    assert len({it["id"] for it in items}) == len(items)
    for row, it in zip(gold, by_section["gold"], strict=True):
        assert it["id"] == f"gold:{row['org']}:{row['filing_id']}"
        assert {f["name"]: f["draft"] for f in it["fields"]} == {
            f["name"]: row[f["name"]] for f in it["fields"]
        }
    fa = read_jsonl(ROOT / "eval/false-alarms/sample.jsonl")
    assert [it["fields"][0]["draft"] for it in by_section["false_alarms"]] == [
        r["judgement"] for r in fa
    ]


def test_items_carry_no_conclusion():
    for it in build_items(ROOT, texts):
        for f in it["fields"]:
            assert not {"status", "value", "conclusion", "reviewed"} & set(f)


def test_engine_output_and_excerpts_point_into_the_filing():
    gold = next(it for it in build_items(ROOT, texts) if it["section"] == "gold")
    tz = next(f for f in gold["fields"] if f["name"] == "timezone")
    assert tz["engine"]["value"] == ["ET"]
    assert tz["engine"]["pattern"]
    for ex in tz["excerpts"]:
        a, b = ex["mark"]
        assert RULE[ex["start"] : ex["end"]] == ex["text"][a:b]
    carve = next(f for f in gold["fields"] if f["name"] == "carve_out")
    assert any("dies" in ex["text"] and ex["page"] == 3 for ex in carve["excerpts"])


def test_locate_gives_page_and_section():
    at = RULE.index("Example Bureau")
    where = locate(RULE, "KEX:1", at, at + 7)
    assert where["page"] == 2
    assert where["section"] == "Source Agency"
    assert locate(RULE, "KEX:1", RULE.index("dies"), 0)["page"] == 3


def test_cue_excerpts_are_capped_and_do_not_repeat():
    found = cue_excerpts(RULE, "KEX:1", "comparator", limit=2)
    assert 0 < len(found) <= 2
    assert len({ex["start"] for ex in found}) == len(found)


def test_items_without_text_still_list_the_drafts():
    items = build_items(ROOT)
    pair = next(it for it in items if it["section"] == "pairs")
    assert pair["engine"] is None
    assert all(f["excerpts"] == [] for f in pair["fields"])
    assert pair["fields"][0]["name"] == "same_underlying"


def test_page_is_self_contained_and_escapes_the_data():
    items = build_items(ROOT, texts)
    items[0]["title"] = "</script><script>alert(1)</script>"
    docs = {
        "KEX:1": {"file": "x.pdf", "url": "https://example.org/x.pdf", "sha256": "0", "text": RULE}
    }
    page = render_html(payload(items, docs, {"README.md": "abc"}, {"gold"}))
    template = (ROOT / "src/rrlint/review_sheet.html").read_text()
    assert page.count("</script>") == template.count("</script>")
    assert "<script src" not in page and "<link" not in page and "@import" not in page
    assert '"hide_engine":["gold"]' in page


def test_cli_builds_offline_and_leaves_labels_untouched(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    before = {name: (ROOT / name).read_bytes() for name in LABEL_FILES}
    out = tmp_path / "sheet.html"
    assert (
        main(
            ["review", "sheet", "--offline", "--cache", str(tmp_path / "cache"), "--out", str(out)]
        )
        == 0
    )
    assert "159 items" in capsys.readouterr().out
    page = out.read_text()
    assert FORMAT in page
    assert {name: (ROOT / name).read_bytes() for name in LABEL_FILES} == before
    assert not (tmp_path / "cache" / "http").exists()
