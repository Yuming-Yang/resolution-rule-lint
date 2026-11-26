"""Deterministic extraction of a :class:`RuleSpec` from rule text.

Every rule is a regular expression with an ID (``pattern`` on the resulting
Field) and returns the span of the text it matched, so each value can be
checked against its evidence. Rules were written on the dev split of the gold
set only (eval/gold/selection.jsonl).

The text can be a whole CFTC filing (the terms region is found first) or a
rule pasted by a user.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterable

from rrlint.schema import NOT_STATED, Field, RuleSpec, Span
from rrlint.sections import terms_region

ICASE = re.IGNORECASE


# ---------------------------------------------------------------- the region


def rule_region(text: str) -> tuple[int, int]:
    """Offsets of the resolution terms inside a filing (the whole text otherwise)."""
    start, end = terms_region(text)
    if start == 0:
        m = re.search(r"Terms\s*&\s*Conditions", text)
        if m:
            start = m.start()
    tail = re.search(r"APPENDIX B\b|Appendix B\s*[–—-]", text[start:end])
    if tail:
        end = start + tail.start()
    return start, end


@functools.cache
def _compile(pattern: str, flags: int) -> re.Pattern:
    """Compile with every literal space (outside a character class) matching one or more spaces.

    :func:`extract` turns every whitespace character into a space first, keeping
    offsets, so a rule written with single spaces also matches across line breaks.
    """
    out, in_class, escaped = [], False, False
    for ch in pattern:
        if escaped:
            out.append(ch)
            escaped = False
        elif ch == "\\":
            out.append(ch)
            escaped = True
        elif ch == "[":
            in_class = True
            out.append(ch)
        elif ch == "]":
            in_class = False
            out.append(ch)
        elif ch == " " and not in_class:
            out.append(" +")
        else:
            out.append(ch)
    return re.compile("".join(out), flags)


def _first(pattern: str, text: str, start: int, end: int, flags: int = ICASE) -> re.Match | None:
    return _compile(pattern, flags).search(text, start, end)


def _all(pattern: str, text: str, start: int, end: int, flags: int = ICASE) -> list[re.Match]:
    return list(_compile(pattern, flags).finditer(text, start, end))


def _span(m: re.Match, group: int | str = 0) -> Span:
    return Span(m.start(group), m.end(group))


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _payout(text: str, start: int, end: int) -> tuple[int, int]:
    """The payout criterion or condition, up to the next field (or 2,500 characters)."""
    m = _first(
        r"Payout Criterion:|Payout (?:Criterion|Condition) for the Contract", text, start, end, 0
    )
    if not m:
        return start, end
    stop = _first(
        r"Expiration Date|Last Trading|Minimum Tick|Settlement Date|Trading Prohibitions",
        text,
        m.end(),
        end,
        0,
    )
    return m.start(), min(stop.start() if stop else end, m.start() + 2500)


def _question(text: str, start: int, end: int) -> re.Match | None:
    return _first(r"(?:Official )?Product Name:\s*(?P<q>[^\n]{5,300})", text, 0, end, 0)


# ---------------------------------------------------------------- source

_SOURCE_PATTERNS = [
    (
        "source.kalshi",
        r"The Source Agenc(?:y|ies) (?:is|are)(?:,? in hierarchical order,)?\s+"
        r"(?P<v>.+?)(?=\s*(?:,|\(|\.\s|\.$| with fallback| and |$))",
    ),
    (
        "source.pmus",
        r"Primary Sources?:\s*(?P<v>.+?)(?=\s*(?:;|\.\s+(?:The Exchange|All instructions|"
        r"Secondary|For |If |Where )|\s+The Exchange| responsible for|, including|\s●|\s•|$))",
    ),
    ("source.free", r"resolution source (?:for this market )?(?:is|will be)\s+(?P<v>[^.;\n]+)"),
]

_MEDIA = (
    r"new york times|associated press|\breuters\b|bloomberg|\baxios\b|politico|\bcnn\b|"
    r"fox news|msnbc|\bnbc\b|\babc\b|\bcbs\b|wall street journal|washington post|variety|"
    r"credible report|news (?:agenc|outlet|report)|media"
)
_STATEMENT = (
    r"white house|president|congress|federal register|press release|official announcement|"
    r"announce|electoral authorit|certif|<person>|\{participant\}|organizing body|team, league|"
    r"\bapple\b|spacex|\bnbc\b|saturday night live"
)
_DATA = (
    r"bureau|statistics|department|administration|noaa|weather|benchmarks|index|billboard|"
    r"association|federation|ncaa|league|blockchain|metr\b|pacer|challenger|carbon arc|"
    r"fanatics|resort|data|survey|census|treasury|reserve|court|records"
)
_EXCHANGE = r"^the exchange\b|^kalshi\b"


def _clean_source(value: str) -> str:
    value = _norm(value).strip(" .;:“”\"'")
    value = re.sub(r"^(?:the|an?)\s+|^https?://(?:www\.)?", "", value, flags=ICASE)
    return value.lower()


def _source_kind(primary: str, all_sources: str) -> str:
    p = primary.lower()
    if re.search(_EXCHANGE, p):
        return "venue_determination"
    if re.search(_STATEMENT, p, ICASE) and not re.search(r"bureau|statistics", p):
        return "official_statement"
    if re.search(_MEDIA, p, ICASE):
        return "media_consensus"
    if re.search(_DATA, p, ICASE):
        return "official_data"
    if re.search(r"uma|oracle|token holders", all_sources, ICASE):
        return "oracle_vote"
    return "other"


def _sources(text: str, start: int, end: int, spec: RuleSpec) -> None:
    for pid, pattern in _SOURCE_PATTERNS:
        m = _first(pattern, text, start, end)
        if m and m.group("v").strip():
            primary = _clean_source(m.group("v"))
            spec.source_primary = Field(primary, _span(m, "v"), pid)
            sentence_end = text.find(". ", m.end(), end)
            sentence = text[m.start() : sentence_end if sentence_end > 0 else end]
            spec.source_kind = Field(_source_kind(primary, sentence), _span(m), f"kind.{pid}")
            break
    else:
        spec.source_primary = Field(NOT_STATED, None, "source.none")
        spec.source_kind = Field(NOT_STATED, None, "kind.none")

    fallback = _first(
        r"Secondary Sources?:|substitute Sources|with fallback|in hierarchical order|"
        r"Source Agencies are|alternative sources?|backup source|next Source Agency",
        text,
        start,
        end,
    )
    spec.source_fallbacks = (
        Field("stated", _span(fallback), "fallback.cue")
        if fallback
        else Field(NOT_STATED, None, "fallback.none")
    )
    order = _first(
        r"in hierarchical order|in that hierarchical order|Secondary Sources?:", text, start, end
    )
    spec.source_order = (
        Field("hierarchical", _span(order), "order.cue")
        if order
        else Field(NOT_STATED, None, "order.none")
    )
    binding = _first(
        r"\binstructions\b[^.]{0,120}?(?:provided for convenience only|not part of the binding)",
        text,
        start,
        end,
    )
    spec.source_binding = (
        Field("non_binding_instructions", _span(binding), "binding.convenience")
        if binding
        else Field(NOT_STATED, None, "binding.none")
    )


# ---------------------------------------------------------------- time

_TZ = [
    ("ET", r"\b(?:ET|EST|EDT)\b|Eastern (?:Standard |Daylight )?Time"),
    ("CT", r"\b(?:CT|CST|CDT)\b|Central (?:Standard |Daylight )?Time"),
    ("MT", r"\b(?:MT|MST|MDT)\b|Mountain (?:Standard |Daylight )?Time"),
    ("PT", r"\b(?:PT|PST|PDT)\b|Pacific (?:Standard |Daylight )?Time"),
    ("UTC", r"\b(?:UTC|GMT)\b"),
    ("JST", r"\bJST\b"),
    ("local", r"local (?:standard )?time"),
]
_CLOCK = r"\b\d{1,2}(?::\d{2}(?::\d{2})?)?\s?(?:AM|PM|a\.m\.|p\.m\.)"
_ANY_TZ = "|".join(p for _, p in _TZ)
_GLOBAL_TZ = r"(?:interpreted|measured|expressed|stated) in Eastern Time|All times[^.]{0,40}Eastern"


def _time(text: str, start: int, end: int, spec: RuleSpec) -> None:
    zones, first = [], None
    for code, pattern in _TZ:
        m = _first(pattern, text, start, end, 0 if code != "local" else ICASE)
        if m:
            zones.append(code)
            first = first or m
    spec.timezone = Field(sorted(zones), _span(first) if first else None, "tz.tokens")

    unzoned = None
    if not _first(_GLOBAL_TZ, text, start, end):
        placeholder = _first(r"<\s*time\s*>", text, start, end)
        if placeholder:
            unzoned = placeholder
        else:
            for m in _all(_CLOCK, text, start, end, 0):
                s0 = max(text.rfind(". ", start, m.start()), start)
                s1 = text.find(". ", m.end(), end)
                sentence = text[s0 : s1 if s1 > 0 else end]
                if re.search(r"Expiration|Last Trading|Settlement", sentence):
                    continue
                if not re.search(_ANY_TZ, sentence, ICASE):
                    unzoned = m
                    break
    spec.unzoned_time = (
        Field("yes", _span(unzoned), "tz.unzoned") if unzoned else Field("no", None, "tz.zoned")
    )

    inclusive = _first(
        r"on or before|on or after|inclusive of the first and last|[“\"']?Between[”\"']? is "
        r"inclusive|exclude the (?:specified|stated) (?:date|time)|[“\"']Before[”\"'] and "
        r"[“\"']after[”\"'] exclude|exclusive of",
        text,
        start,
        end,
    )
    spec.window_inclusive = (
        Field("stated", _span(inclusive), "window.inclusive")
        if inclusive
        else Field(NOT_STATED, None, "window.none")
    )

    early = _first(
        r"sooner of|moved to an earlier date|accelerated basis|first 10:00 AM(?: ET)? following|"
        r"earlier of:? \(i\) the day (?:on which the Payout Condition is met|on which the "
        r"designated Source publishes sufficient data to determine conclusively)",
        text,
        start,
        end,
    )
    if not early:
        q = _question(text, start, end)
        pmus_earlier = _first(r"earlier of:? \(i\) the day of the release", text, start, end)
        by_date = r"\b(?:by|before) (?:[A-Z][a-z]+ \d|\d|the end|<|\{)"
        if q and pmus_earlier and re.search(by_date, q.group("q")):
            early = pmus_earlier
    spec.early_expiration = (
        Field("yes", _span(early), "expiry.early") if early else Field(NOT_STATED, None, "none")
    )
    exp = _first(r"Expiration Date(?: and Time)?:?\s*(?P<v>[^\n]{10,400})", text, start, end, 0)
    if exp:
        spec.expiration = Field(_norm(exp.group("v")), _span(exp, "v"), "expiry.text")


# ---------------------------------------------------------------- trigger, comparator

_TRIGGERS = [
    (
        "published_by_source",
        r"as (?:first )?published by|reported by the (?:Primary )?Source|documented by the "
        r"Source|as (?:recorded|displayed|reflected|reported) (?:on|in|by)|Source publishes|"
        r"official (?:final )?(?:result|record|leaderboard|box score)s?|rankings? (?:of|for)|"
        r"(?:value|level|price|count|number|figure) of (?:the )?|according to (?:the )?|"
        r"published by|recorded (?:at|on|by)|ranking as first|achieves #|\breports?\b",
    ),
    ("announced", r"\bannounce(?:s|d|ment)?\b"),
    ("reported", r"as reported by (?:the )?Sources?"),
    ("confirmed", r"\bcertif(?:y|ied|ication)\b|confirm(?:s|ed|ation)\b"),
    (
        "occurs",
        r"has become law|becomes law|is enacted|issues an? (?:executive order|order)|has filed|"
        r"\bfiled\b|conducts|\battends?\b|is (?:reduced|modified|ended)|reduced, modified|"
        r"\boccurs\b|takes place",
    ),
]


def _trigger(text: str, start: int, end: int, spec: RuleSpec) -> None:
    p0, p1 = _payout(text, start, end)
    under = _first(r"Underlying[:\s]+(?P<u>.{0,600})", text, start, end, 0)
    scopes = [(p0, p1)] + ([(under.start(), under.end())] if under else [])
    found: dict[str, re.Match] = {}
    for name, pattern in _TRIGGERS:
        for s0, s1 in scopes:
            m = _first(pattern, text, s0, s1)
            if m:
                found.setdefault(name, m)
                break
    if "reported" in found:
        found.pop("published_by_source", None)
    if (
        "published_by_source" in found
        and spec.source_kind
        and spec.source_kind.value
        in (
            "official_data",
            "other",
        )
    ):
        found = {"published_by_source": found["published_by_source"]}
    elif "published_by_source" in found and len(found) > 1:
        found.pop("published_by_source")
    if "confirmed" in found and len(found) > 1:
        found = {"confirmed": found["confirmed"]}
    if found:
        first = min(found.values(), key=lambda m: m.start())
        spec.trigger_basis = Field(sorted(found), _span(first), "trigger.cues")
    else:
        spec.trigger_basis = Field(NOT_STATED, None, "trigger.none")


_OPS = {
    "above": ">",
    "below": "<",
    "exactly": "==",
    "equal to": "==",
    "at least": ">=",
    "at most": "<=",
    "between": "between",
}


def _ops_in(words: Iterable[str]) -> set[str]:
    return {_OPS[w.strip().lower()] for w in words if w.strip().lower() in _OPS}


def _comparator(text: str, start: int, end: int, spec: RuleSpec) -> None:
    ops: set[str] = set()
    first = None
    for m in _all(r"<(?P<alts>[a-z ]+(?:/[a-z ]+)+)>", text, start, end):
        found = _ops_in(m.group("alts").split("/"))
        if found:
            ops |= found
            first = first or m
    listed = _first(
        r"(?:Possible (?:values|conditions) include|will be one of the following)"
        r"(?P<l>[^.]{0,400})",
        text,
        start,
        end,
    )
    if listed:
        ops |= _ops_in(
            re.findall(
                r"[“\"](above|below|at least|at most|between|exactly)[”\"]", listed.group("l")
            )
        )
        first = first or listed
    for m in _all(
        r"[“\"](above|below|exactly|at least|at most|between) X[”\"]? means", text, start, end
    ):
        ops |= _ops_in([m.group(1)])
        first = first or m
    p0, p1 = _payout(text, start, end)
    for m in _all(
        r"\bis (above|below|at least|at most|exactly|equal to|between)\b(?! Issuance)"
        r"|\b(exceeds?)\b",
        text,
        p0,
        p1,
    ):
        word = (m.group(1) or "").lower()
        ops |= {">"} if m.group(2) else _ops_in([word])
        first = first or m
    spec.comparator = Field(sorted(ops), _span(first) if first else None, "comparator.ops")
    precision = _first(r"\brounded\b|\bprecision\b|decimal place|to the nearest", text, start, end)
    spec.precision = (
        Field("stated", _span(precision), "precision.cue")
        if precision
        else Field(NOT_STATED, None, "precision.none")
    )


# ---------------------------------------------------------------- revisions, carve-outs, discretion

_FIRST_RELEASE = (
    r"as first published|initial,? non-preliminary|first official (?:final )?(?:result|"
    r"publication)|first record of|only the first official publication|ranking as first "
    r"published|first (?:published|release) (?:value|figure|data)|"
    r"shall not supersede earlier values"
)
_LATEST = (
    r"revisions to the underlying made after expiration will not be accounted|"
    r"revisions? (?:reported|published) after expiration|revised data will be used only if|"
    r"shows at expiration governs|data source error|reported by expiration"
)


def _revisions(text: str, start: int, end: int, spec: RuleSpec) -> None:
    m = _first(_FIRST_RELEASE, text, start, end)
    if m:
        spec.revisions = Field("first_release", _span(m), "revision.first")
        return
    m = _first(r"final (?:revised|release|estimate|value)", text, start, end)
    if m:
        spec.revisions = Field("final", _span(m), "revision.final")
        return
    m = _first(_LATEST, text, start, end)
    if m:
        spec.revisions = Field("latest_before_expiration", _span(m), "revision.latest")
        return
    spec.revisions = Field(NOT_STATED, None, "revision.none")


_CARVE_OUTS = [
    ("death", r"\bdies\b|\bdeath of\b|death or act|incapacitat"),
    (
        "cancellation",
        r"\b(?:is|are|be|been|was|were|gets?)\s+(?:abandoned,\s+)?(?:canceled|cancelled)\b|"
        r"cancell?ation or indefinite|cancell?ed (?:and|or|outright)|\babandoned\b",
    ),
    (
        "postponement",
        r"\b(?:is|are|was|were)\s+postponed|postponed (?:or|and) (?:rescheduled|delayed)|"
        r"postponed past|not resumed within",
    ),
    ("last_traded_price", r"last (?:traded|fair)(?: market)? prices?|last traded fair price"),
    (
        "void",
        r"(?:market|contract)s? (?:will|shall) be (?:void|voided)|\bvoid the (?:market|contract)",
    ),
]


def _carve_outs(text: str, start: int, end: int, spec: RuleSpec) -> None:
    found = {}
    for name, pattern in _CARVE_OUTS:
        m = _first(pattern, text, start, end)
        if m:
            found[name] = m
    if found:
        first = min(found.values(), key=lambda m: m.start())
        spec.carve_out = Field(sorted(found), _span(first), "carve.cues")
    else:
        spec.carve_out = Field(NOT_STATED, None, "carve.none")
    m = _first(
        r"sole discretion|Market Outcome Review|Outcome Review Process|retains the authority|"
        r"Exchange will resolve such dispute|in its discretion",
        text,
        start,
        end,
    )
    spec.discretion = (
        Field("stated", _span(m), "discretion.cue") if m else Field(NOT_STATED, None, "none")
    )
    contingency = _first(r"Contingenc(?:y|ies):", text, start, end, 0)
    if contingency:
        spec.contingencies = Field("stated", _span(contingency), "contingency.section")


# ---------------------------------------------------------------- vague terms

# Predicates that have decided real disputes (docs/dispute-cases.md). A term
# counts as vague when it appears in the question or payout criterion and no
# sentence in the rule defines it.
VAGUE_TERMS = {
    "suit": r"\bsuits?\b",
    "invasion": r"\binva(?:de|des|sion)\b",
    "ban": r"\bbann?(?:ed|s)?\b",
    "deal": r"\bdeals?\b",
    "agreement": r"\bagreements?\b",
    "permanent": r"\bpermanent(?:ly)?\b",
    "ceasefire": r"\bcease-?fires?\b",
    "perform": r"\bperform(?:s|ed|ance)?\b",
    "approve": r"\bapprov(?:e|es|ed|al)\b",
    "launch": r"\blaunch(?:es|ed)?\b",
    "strike": r"\bstrikes?\b",
    "involved": r"\binvolved\b|\binvolvement\b",
    "equivalent": r"\bor equivalent\b",
    "metaverse": r"\bmetaverse\b",
    "eliminate": r"\beliminat(?:e|es|ed)\b",
}
_DEFINITION = (
    r"means|refers? to|is defined|shall mean|for (?:the )?purposes? of|qualif(?:y|ies|ying)|"
    r"does not (?:constitute|count|satisfy)|do not (?:constitute|count|satisfy)|"
    r"is encompassed|counts? as|is sufficient"
)
# Senses of a listed word that are not the disputed one.
_EXEMPT = {
    "launch": r"rocket|spacecraft|starship|falcon|<rocket>",
    "suit": r"\bfiled?\b|lawsuit|court|complaint",
    "strike": r"<value>|strike (?:price|level)",
}


def _vague(text: str, start: int, end: int, spec: RuleSpec) -> None:
    p0, p1 = _payout(text, start, end)
    p1 = min(p1, p0 + 500)  # the criterion itself, not the clarifications after it
    q = _question(text, start, end)
    scopes = [(p0, p1)] + ([(q.start("q"), q.end("q"))] if q else [])
    sentences = re.split(r"(?<=[.;])\s+|\s●\s", text[start:end])
    found: dict[str, re.Match] = {}
    for term, pattern in VAGUE_TERMS.items():
        for s0, s1 in scopes:
            m = _first(pattern, text, s0, s1)
            if not m:
                continue
            context = text[max(start, m.start() - 80) : m.end() + 80]
            if term in _EXEMPT and re.search(_EXEMPT[term], context, ICASE):
                continue
            # Defined if a sentence with the term, or the sentence after it, defines it.
            defined = any(
                re.search(_DEFINITION, " ".join(sentences[i : i + 2]), ICASE)
                for i, sentence in enumerate(sentences)
                if re.search(pattern, sentence, ICASE)
            )
            if not defined:
                found.setdefault(term, m)
    if found:
        first = min(found.values(), key=lambda m: m.start())
        spec.vague_terms = Field(sorted(found), _span(first), "vague.terms")
    else:
        spec.vague_terms = Field([], None, "vague.none")


# ---------------------------------------------------------------- entry point


def extract(text: str, venue: str | None = None) -> RuleSpec:
    text = re.sub(r"\s", " ", text)  # same length, so spans still index the original
    start, end = rule_region(text)
    spec = RuleSpec(venue=venue)
    q = _question(text, start, end)
    if q:
        spec.question = Field(_norm(q.group("q")).strip('“”"'), _span(q, "q"), "question.label")
    under = _first(
        r"The Underlying for (?:this|each) Contract is\s+(?P<u>[^.]{3,400})", text, start, end, 0
    )
    if under:
        spec.underlying = Field(_norm(under.group("u")), _span(under, "u"), "underlying.sentence")
    _sources(text, start, end, spec)
    _time(text, start, end, spec)
    _comparator(text, start, end, spec)
    _trigger(text, start, end, spec)
    _revisions(text, start, end, spec)
    _carve_outs(text, start, end, spec)
    _vague(text, start, end, spec)
    return spec
