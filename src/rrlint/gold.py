"""Gold set for the extraction evaluation: selection, split and label files.

Selection is fixed before any extraction rule is written (SPEC, Evaluation):
about 40 Kalshi and 20 Polymarket US product filings from the downloaded
sample, stratified by a coarse category from the title, then split half into
``dev`` (rules may be tuned on it) and half into ``test`` (scored once).
Filings that were read while building M1 go to ``dev``.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

CATEGORIES: dict[str, str] = {
    "weather": r"temperature|snow|rain|hurricane|storm|weather|earthquake|climate|tornado",
    "economics": r"cpi|inflation|gdp|payroll|unemploy|jobs|fed\b|fomc|rate|treasury|debt|"
    r"gas price|housing|home sales|mortgage|retail|deficit|recession|tariff|statistic",
    "financial": r"s&p|nasdaq|dow|index value|stock|ipo|earnings|market cap|usa\d{2,3}|"
    r"japan225|price contract",
    "crypto": r"bitcoin|btc|ether|crypto|solana|doge|xrp|token|coin",
    "politics": r"elect|president|senate|house|governor|mayor|congress|bill|law|court|"
    r"pardon|approval|nominat|cabinet|leader|minister|party|vote|shutdown|impeach",
    "sports": r"win|game|match|team|nfl|nba|mlb|nhl|league|cup|championship|player|score",
    "culture": r"album|song|movie|film|oscar|grammy|emmy|rotten|spotify|billboard|netflix|"
    r"box office|tv|show|award|celebrity|app store|chart",
    "mentions": r"\bsay\b|mention|\bsaid\b",
    "tech_science": r"\bai\b|model|launch|spacecraft|space|science|tech|openai|anthropic",
}
_COMPILED = {k: re.compile(v, re.IGNORECASE) for k, v in CATEGORIES.items()}

# Read while building M1 (DECISIONS.md, M2 entry); never placed in the test split.
SEEN_IN_M1 = {46410, 46419, 46495, 46905, 46987, 47082, 47198, 47832, 61368, 68250}

GOLD_SIZES = {"KEX": 40, "QCEX": 20}


def category_of(title: str) -> str:
    for name, pattern in _COMPILED.items():
        if pattern.search(title):
            return name
    return "other"


def _rank(seed: int, org: str, filing_id: int) -> str:
    return hashlib.sha256(f"gold:{seed}:{org}:{filing_id}".encode()).hexdigest()


def select(candidates: list[dict], seed: int = 0) -> list[dict]:
    """Pick and split the gold set.

    ``candidates`` are dicts with ``org``, ``filing_id`` and ``title``. Within
    each venue, categories are visited round-robin (largest first) so small
    categories are represented; inside a category filings are ranked by hash.
    The split then alternates dev/test along that order within each venue, so
    each split gets about half of every category.
    """
    out: list[dict] = []
    for org, size in GOLD_SIZES.items():
        groups: dict[str, list[dict]] = defaultdict(list)
        for c in candidates:
            if c["org"] == org:
                groups[category_of(c["title"])].append(c)
        for members in groups.values():
            members.sort(key=lambda c: _rank(seed, org, c["filing_id"]))
        order = sorted(groups, key=lambda k: (-len(groups[k]), k))
        picked: list[dict] = []
        depth = 0
        while len(picked) < size and any(len(groups[k]) > depth for k in order):
            for k in order:
                if len(picked) < size and len(groups[k]) > depth:
                    picked.append(groups[k][depth])
            depth += 1
        for i, c in enumerate(picked):
            cat = category_of(c["title"])
            split = "dev" if i % 2 == 0 else "test"
            if c["filing_id"] in SEEN_IN_M1:
                split = "dev"
            out.append(
                {
                    "org": org,
                    "filing_id": c["filing_id"],
                    "category": cat,
                    "split": split,
                    "title": c["title"],
                }
            )
    return out


def load_selection(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def candidates(data: Path) -> list[dict]:
    """Sampled product filings whose terms have a text layer (and, for Kalshi, an Appendix A)."""
    from rrlint.corpus import load_index, read_jsonl

    sample = json.loads((data / "sample.json").read_text())["filings"]
    in_sample = {
        (key.split("-")[0], i)
        for key, ids in sample.items()
        if key.endswith("products")
        for i in ids
    }
    titles = {
        (org, r.filing_id): r.title for org in GOLD_SIZES for r in load_index(org, "products", data)
    }
    text = {(t["org"], t["filing_id"]): t for t in read_jsonl(data / "document-text.jsonl")}
    out = []
    for org, filing_id in sorted(in_sample):
        t = text.get((org, filing_id))
        if t and t["text_layer"] and (org == "QCEX" or t["appendix_a"]):
            out.append({"org": org, "filing_id": filing_id, "title": titles[(org, filing_id)]})
    return out
