"""Find candidate Kalshi–Polymarket US pairs on the same underlying.

Matching is by topic: a hand-written list of regular expressions applied to
filing titles. A topic with filings on both venues yields candidate pairs; a
person then decides which pairs really share an underlying (SPEC, Evaluation 4).
Kalshi files mostly one contract per title ("Will the high temperature in
<city> be ...?"), Polymarket US mostly families ("Temperature Contract"), so
a topic match is only a starting point.
"""

from __future__ import annotations

import re
from collections import defaultdict

from rrlint.cftc import ListingRow

TOPICS: dict[str, str] = {
    "temperature": r"\btemperature|\bhigh temp|\bhighest temp",
    "snowfall": r"\bsnow",
    "rainfall": r"\brain(fall)?\b",
    "earthquake": r"\bearthquake",
    "hurricane_storm": r"\bhurricane|\bstorm|\bweather event count",
    "sp500": r"s&p ?500|\busa500\b|\binx\b",
    "nasdaq": r"nasdaq|\busa100\b",
    "dow": r"\bdow\b|\busa30\b",
    "nikkei": r"nikkei|japan225",
    "bitcoin": r"\bbitcoin|\bbtc\b",
    "ether": r"\bether(eum)?\b|\beth\b",
    "solana_xrp_doge": r"\bsolana\b|\bxrp\b|\bdoge(coin)?\b",
    "cpi_inflation": r"\bcpi\b|inflation|consumer price",
    "jobs": r"payroll|unemployment|jobless|\badp\b|labor statistic",
    "gdp": r"\bgdp\b",
    "fed_rates": r"\bfed\b|fomc|federal funds|rate value",
    "treasury_yield": r"treasury .*yield|par yield|\bdebt\b",
    "gas_price": r"gas price|gasoline",
    "approval_rating": r"approval rating|approval\b",
    "leader_departure": r"leave office|departure|out as|remain .*leader",
    "pardon_clemency": r"pardon|clemency|commut",
    "election_winner": r"elect(ion|ed)? .*win|winner contracts|win the .*election",
    "party_control": r"chamber control|control (of )?the (house|senate)",
    "rotten_tomatoes": r"rotten tomatoes",
    "streaming_charts": r"spotify|billboard|netflix|app store",
    "super_bowl_halftime": r"halftime|headliner",
    "mentions": r"\bsay\b|\bmention|\bsaid\b",
    "ai_models": r"\bai model|\bllm\b|flagship model|model rank",
}

_COMPILED = {name: re.compile(pattern, re.IGNORECASE) for name, pattern in TOPICS.items()}


def topics_of(title: str) -> list[str]:
    return [name for name, pattern in _COMPILED.items() if pattern.search(title)]


def by_topic(rows: list[ListingRow]) -> dict[str, list[ListingRow]]:
    out: dict[str, list[ListingRow]] = defaultdict(list)
    for row in rows:
        for topic in topics_of(row.title):
            out[topic].append(row)
    return out


def topic_table(kalshi: list[ListingRow], pmus: list[ListingRow]) -> list[tuple[str, int, int]]:
    """(topic, Kalshi filings, Polymarket US filings) for every topic, both-sided first."""
    k, p = by_topic(kalshi), by_topic(pmus)
    rows = [(t, len(k.get(t, [])), len(p.get(t, []))) for t in TOPICS]
    return sorted(rows, key=lambda r: (-(r[1] > 0 and r[2] > 0), -min(r[1], r[2]), r[0]))


_TITLE_STOP = {
    "will",
    "the",
    "be",
    "of",
    "in",
    "on",
    "a",
    "an",
    "by",
    "for",
    "at",
    "to",
    "contract",
    "contracts",
    "or",
    "and",
    "what",
    "how",
    "many",
    "much",
    "is",
    "than",
}


def _title_tokens(title: str) -> set[str]:
    title = re.sub(r"<[^>]*>|\{[^}]*\}|\([A-Z0-9]+\)", " ", title.lower())
    return {t for t in re.findall(r"[a-z0-9&]+", title) if t not in _TITLE_STOP}


def candidate_pairs(
    kalshi: list[ListingRow], pmus: list[ListingRow], per_topic: int = 3
) -> list[dict]:
    """For each two-sided topic, Polymarket US filings matched to the most similar Kalshi title.

    Within a topic, Polymarket US filings are taken newest first; the Kalshi match
    is the highest title-token Jaccard, ties broken by the newer filing.
    """
    k_by, p_by = by_topic(kalshi), by_topic(pmus)
    out = []
    for topic in TOPICS:
        ks, ps = k_by.get(topic, []), p_by.get(topic, [])
        if not ks or not ps:
            continue
        for p in sorted(ps, key=lambda r: r.filing_id, reverse=True)[:per_topic]:
            pt = _title_tokens(p.title)

            def score(k: ListingRow, pt: set[str] = pt) -> tuple[float, int]:
                kt = _title_tokens(k.title)
                union = pt | kt
                return (len(pt & kt) / len(union) if union else 0.0, k.filing_id)

            best = max(ks, key=score)
            out.append(
                {
                    "topic": topic,
                    "pmus": p.filing_id,
                    "pmus_title": p.title,
                    "kalshi": best.filing_id,
                    "kalshi_title": best.title,
                }
            )
    return out
