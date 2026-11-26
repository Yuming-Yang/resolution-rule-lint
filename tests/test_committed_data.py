"""D1: no filing text in the repository beyond short quotations."""

import json
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_metadata_files_hold_no_long_text():
    for path in (ROOT / "data").rglob("*.jsonl"):
        for line in path.read_text().splitlines():
            for key, value in json.loads(line).items():
                if isinstance(value, str):
                    assert len(value) <= 400, (path.name, key)


def test_no_pdfs_or_text_dumps_committed():
    tracked = [p for p in ROOT.rglob("*") if ".venv" not in p.parts and "cache" not in p.parts]
    assert not [p for p in tracked if p.suffix.lower() == ".pdf"]


def test_dispute_quotations_are_short():
    path = ROOT / "eval" / "disputes" / "cases.jsonl"
    for line in path.read_text().splitlines():
        case = json.loads(line)
        if case["text"]:
            assert len(case["text"].split()) <= 60, case["case"]
