# resolution-rule-lint

Prediction-market contracts with the same headline can settle differently because their resolution rules name different sources, cut-offs and edge cases; `rrlint` reads the rule text, flags what it leaves open, and compares two rules field by field.

It is built on the contract terms that Kalshi and Polymarket US file with the CFTC, which are public regulatory records. It uses regular expressions only: no language model, no price data, and no scraping of either venue's website.

> **Status.** Every evaluation label in this repository is a draft that has not yet been reviewed. Figures marked *pending review* are not yet results.

## Demo

```bash
uv sync
uv run rrlint check examples/suit.txt
```

```text
warn  RR001 The rule has a deadline but names no time zone.
warn  RR002 The rule does not say whether the first and last moments of the period count.
warn  RR003 The rule does not say whether the event must happen, be announced, be reported or be confirmed by the deadline.
warn  RR004 The outcome rests on media reporting with no rule for conflicting reports.  [at "a consensus of credible reporting"]
warn  RR005 Only one source (consensus of credible reporting) is named and nothing says what happens if it is late, wrong or discontinued.  [at "a consensus of credible reporting"]
warn  RR007 "suit" decides the outcome and is not defined in the rule.  [at "suit"]
0 errors, 6 warnings, 0 notes
```

`examples/suit.txt` is a synthetic rule shaped like the 2025 "Zelensky suit" dispute. Other uses:

| Who | Command | Output |
| --- | --- | --- |
| A trader hedging "the same event" on two venues | `rrlint diff a.txt b.txt` | the fields that differ, each with a scenario in which the two contracts settle differently |
| A journalist about to quote odds | `rrlint check rules.txt --card` | a one-page plain-English card: what decides the contract, edge cases, ambiguities |
| A researcher | `rrlint report` | [docs/report.md](docs/report.md) and `docs/report.html`: rule quality by venue and year, and what amendments change |

`rrlint check` also takes a PDF or a downloaded filing (`KEX:56214`), reads standard input with `-`, prints JSON with `--json`, and exits with status 1 when it finds an error, so it can run in CI over a rule file.

## Results

Every number comes from one command; outputs are in `results/`. All labels are pending review.

| Evaluation | Command | Result |
| --- | --- | --- |
| Field extraction, 31 dev filings | `rrlint eval extraction --split dev` | 97.4% over 15 fields (rules tuned here), *pending review* |
| Field extraction, 29 held-out test filings | `rrlint eval extraction --split test` | 87.6%, *pending review* |
| Dispute recall, 18 cases with rule text | `rrlint eval disputes` | 16 of 18 flagged in the dispute's category; 4 of 6 on full filings, see below; *pending review* |
| False alarms, 200 filings with no known dispute | `rrlint eval false-alarms` | 2.1 warnings per filing; 38 of 48 judged findings are real gaps (79%), counted by the same command from the `judgement` field of `eval/false-alarms/sample.jsonl` (2 judged unclear left out), *pending review* |
| Real Kalshi / Polymarket US pairs (24) | `rrlint eval pairs` | per-field difference detection: precision 0.71, recall 0.88, *pending review* |
| One-field edits to 60 filings | `rrlint eval synthetic` | edited field reported in 85–100% of pairs; 100 of 100 control edits show no difference; *pending review* |

How to read them:

- **Extraction.** The 10-point gap between dev and test is the overfitting the split was set up to measure. The weakest fields on test are `source_kind` (55%) and `trigger_basis` (59%), which depend on judgement more than on wording.
- **Dispute recall is not as good as 16/18 looks.** Twelve of the 18 texts are titles or fragments quoted in news coverage (D3). Short texts lack most clauses, so the linter flags almost every category on them; a linter that flagged everything would score 18/18. The informative figure is the 6 cases with a full CFTC filing: 4 of 6. The two misses are an NFL win-total contract (the dispute was an operational error the text cannot show) and a mention contract disputed over word forms that the filing does define. Several vague words in the linter's list were chosen from these same disputes, so vague-predicate recall is partly by construction; without those matches recall is 11 of 12.
- **False alarms** are what keeps recall honest. RR002 (period boundary not stated) fires on three quarters of filings: true of the filings, too noisy as a warning.

### What the corpus shows

From [docs/report.md](docs/report.md) (linter findings on the downloaded filings, not hand-checked):

- A **death clause**, which settles a Yes at the last traded price when the event follows a person's death, appears in 72% of sampled Kalshi filings certified in 2026 against 3% in 2025.
- The share of Kalshi filings naming a **single source with no fallback** fell from 85% (2024) to 19% (2026).
- Kalshi filed **400 amendments in 2026**, against 25–74 a year before; 211 of them are titled "Straightforward amendment". In 7 of 19 sampled redlines the amendment changes a resolution field.

### Five differences between the venues

Paraphrased from the CFTC filings (Polymarket US is QCX LLC). Pending review.

1. **A leader's death.** Kalshi's "Will <leader> leave office before <date>?" (KEX 56214) settles a departure caused only by death at the last traded price. Polymarket US's "Next World Leader Departure" terms (QCEX 63372) do not mention death. *Scenario:* the leader dies in office; Polymarket US plausibly pays Yes, Kalshi pays the pre-death price. This is the mechanism of the 2026 Khamenei dispute.
2. **Which weather record.** Polymarket US snowfall and temperature contracts settle on the NWS Daily Climate Report (QCEX 68175, 68172); Kalshi's 2026 snowfall and rain contracts put The Weather Company first (KEX 67663, 67660). *Scenario:* the two publish different totals for the same station.
3. **Which Dow number.** Polymarket US reads a Chainlink feed's mid at 3:55 PM ET (QCEX 68240); Kalshi uses the official close from S&P Dow Jones Indices (KEX 64822). *Scenario:* the index crosses the strike in the last five minutes.
4. **A moment versus a window.** Both use CF Benchmarks, but Polymarket US asks about the value at one time (QCEX 63414) while Kalshi asks about a trimmed one-hour average by a deadline (KEX 52482). *Scenario:* bitcoin is above the strike at noon and below it at 2:30 PM.
5. **Which release.** Polymarket US Treasury par-yield and earthquake contracts fix the first published value (QCEX 64955, 68421); Kalshi counts revisions until expiration (KEX 60928, 63761). *Scenario:* the source revises a figure across the strike.

## Design trade-offs

- **Rules, not a model.** A model would do better on judgement fields such as `trigger_basis`. It was left out because the author did not want paid calls, a local model needs a separate download decision, and Kalshi's data terms forbid machine-learning use (D4). Every value instead points at the span of text it came from.
- **CFTC filings instead of venue websites.** Both venues' terms restrict collection; the CFTC records are public and come with redlines. The cost: polymarket.com, where most disputes happen, is covered only through rule wording already quoted in news coverage (D3), and filings are templates, not the listed contracts with their dates and strikes.
- **No filing text in the repository.** Only metadata, URLs and SHA-256 hashes are committed; `rrlint corpus fetch` re-downloads the PDFs (D1). Tests use synthetic rules.
- **A held-out split, and an order of commits that shows it.** The gold-set split was committed before any rule, and test labels after the rules were frozen; no rule changed after the test score was seen. The labels and the rules come from the same drafting process, so the test labels have had no independent check yet; that review is pending.
- **"Undetermined" over "equivalent".** Two rules that are both silent on their source or trigger are never reported as the same.
- Rejected along the way: validating redlines against the previous filing (replaced by the clean filing in the same submission) and reading listings in the default order (it skipped 118 filings). Both are in [DECISIONS.md](DECISIONS.md).

## Limitations

- **Text is not the whole rule.** Settlement also depends on each venue's rulebook (for example Kalshi Rule 7.1), clarifications issued after listing, and, on polymarket.com, UMA votes. The linter sees only the text it is given.
- **Templates.** Kalshi files templates with placeholders; a listed contract's date, strike and source can narrow them.
- **Judgement fields are weak.** `source_kind` and `trigger_basis` are below 60% on the test split.
- **Short texts are over-flagged.** On titles and fragments almost every rule fires.
- **Sample, not census.** Documents for 426 of the 5,428 indexed filings were downloaded, and 53 sampled filings have no public terms (37 of the 80 Polymarket US products). Three scanned filings have no text layer and are skipped.
- **Labels are unreviewed drafts from one labelling pass.** There is no second annotator and no agreement figure.
- **No legal advice.** The tool reports what a text leaves open, not how a dispute should be settled.

## Reproduce

```bash
uv sync
uv run rrlint corpus fetch --recorded   # every filing in data/documents.jsonl, checked against its SHA-256
uv run rrlint corpus extract
uv run rrlint eval extraction --split test
uv run rrlint eval disputes
uv run rrlint eval false-alarms
uv run rrlint eval pairs
uv run rrlint eval synthetic
uv run rrlint report
```

A first full reproduction sends about 880 requests (426 filing pages and 454 documents). Requests are spaced two seconds apart, so it takes at least 30 minutes; one run took 36. Responses are cached in `cache/`, so a second run sends none. `--recorded` exits with status 1 if a downloaded document's SHA-256 differs from the one in `data/documents.jsonl`, or a recorded document is no longer listed; the committed row is kept. `rrlint corpus index` and `rrlint corpus sample` rebuild the listing index and the sample from scratch; new filings arrive daily, so a fresh index will differ from the committed one. The corpus is described in [docs/corpus.md](docs/corpus.md); scope, labels and decisions in [SPEC.md](SPEC.md), [eval/gold/GUIDELINES.md](eval/gold/GUIDELINES.md) and [DECISIONS.md](DECISIONS.md); dispute cases and their sources in [docs/dispute-cases.md](docs/dispute-cases.md) and `eval/disputes/cases.jsonl`.

## Development

```bash
uv run ruff check . && uv run ruff format --check . && uv run pytest
```

Tests run offline on synthetic rules written for this project.
