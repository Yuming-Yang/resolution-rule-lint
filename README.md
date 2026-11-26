# resolution-rule-lint

Lint and compare prediction-market resolution rules, built on public CFTC filings.

Work in progress. The scope, evaluation plan and acceptance criteria are in [SPEC.md](SPEC.md); decisions are in [DECISIONS.md](DECISIONS.md).

## Corpus

Kalshi (`KEX`) and Polymarket US (`QCEX`) file the terms of their event contracts with the CFTC. `rrlint corpus` reads the CFTC's public filing listings, draws a stratified sample and downloads the terms and redline PDFs for it. Only metadata, URLs and SHA-256 hashes are committed; the PDFs stay in a git-ignored `cache/` (DECISIONS.md, D1).

```bash
uv run rrlint corpus index      # all listing pages, metadata only (about 220 requests)
uv run rrlint corpus sample     # data/sample.json: about 400 filings, stratified
uv run rrlint corpus fetch      # terms and redline PDFs for the sample (about 800 requests)
uv run rrlint corpus extract    # text of each terms PDF, data/document-text.jsonl
uv run rrlint corpus redlines   # check redline parsing against the clean filing
uv run rrlint corpus stats --out docs/corpus.md
```

Requests are spaced two seconds apart and cached, so a second run sends none. The current numbers are in [docs/corpus.md](docs/corpus.md).

To read one filing:

```bash
uv run rrlint text KEX:47832 --sections    # a filing in the sample, or a PDF path
```

## Extraction

`rrlint.extract` turns rule text into a `RuleSpec` with regular expressions only. Every field keeps the character span it came from.

```bash
uv run rrlint eval extraction --split dev    # results/extraction-dev.json
uv run rrlint eval extraction --split test   # results/extraction-test.json
```

The gold set is 60 filings (40 Kalshi, 20 Polymarket US) split before any rule was written: 31 dev, 29 test. Rules were tuned on dev only and frozen before the test labels were drafted. Accuracy over 15 fields:

| Split | Filings | Field accuracy | Status |
| --- | --- | --- | --- |
| dev | 31 | 97.4% | labels adjudicated against the text |
| test | 29 | 87.6% | **pending author review**; not a result yet |

The gap between dev and test is the overfitting the split exists to measure. The weakest fields on test are `source_kind` and `trigger_basis`, which depend on judgement more than on wording. Labelling rules are in [eval/gold/GUIDELINES.md](eval/gold/GUIDELINES.md).

## Lint and compare

```bash
uv run rrlint check examples/suit.txt           # findings, exit code 1 on an error
uv run rrlint check examples/suit.txt --card    # one-page plain-English card
uv run rrlint check KEX:<filing id> --json      # a downloaded filing, as JSON
uv run rrlint diff QCEX:63372 KEX:56214         # two rules, with splitting scenarios
```

The 13 lint rules (RR001–RR013) are listed in [SPEC.md](SPEC.md). On a synthetic rule modelled on the 2025 "suit" dispute, `rrlint check` reports six warnings: no time zone, no boundary rule, no trigger basis, media consensus with no rule for conflicts, no fallback source, and the undefined word "suit".

### Evaluation

All labels below are drafts, **pending review**.

| Evaluation | Command | Result |
| --- | --- | --- |
| One-field edits to the 60 gold filings | `rrlint eval synthetic` | the edited field is reported in 85–100% of pairs, depending on the field; whitespace and wording edits produce no difference in all 100 control pairs |
| 24 real Kalshi / Polymarket US pairs on the same underlying | `rrlint eval pairs` | all 24 judged materially different; per-field difference detection precision 0.71, recall 0.88 over six fields |
| False alarms on 200 filings with no known dispute | `rrlint eval false-alarms` | 2.1 warnings or errors per filing; 38 of 48 judged findings are real gaps (79%), 24 of 34 excluding the carve-out rule (71%) |

What the numbers say: source, carve-out and revision differences are detected well; the trigger-basis field produces most false differences, as it did in extraction. RR002 (boundary inclusivity) fires on three quarters of filings, which is a finding about the filings as much as about the linter: most do not say whether the deadline day counts.

### Real differences between venues

Paraphrased from the CFTC filings (Polymarket US = QCX LLC); pending the author's review.

1. **A leader's death.** Kalshi's "Will <leader> leave office before <date>?" (KEX filing 56214) settles a departure caused only by death at the last traded price. Polymarket US's "Next World Leader Departure" terms (QCEX filing 63372) do not mention death. *Scenario:* the leader dies in office. Polymarket US plausibly pays Yes on a departure; Kalshi pays the pre-death price. This is the mechanism behind the 2026 Khamenei dispute.
2. **Which weather record.** Polymarket US snowfall and temperature contracts settle on the NWS Daily Climate Report (QCEX 68175, 68172). Kalshi's 2026 snowfall and rain contracts put The Weather Company first and the NWS second (KEX 67663, 67660). *Scenario:* the two publish different daily totals for the same station; each contract settles on its own figure.
3. **Which Dow number.** Polymarket US reads the mid of a Chainlink index feed at 3:55 PM ET (QCEX 68240); Kalshi uses the official close from S&P Dow Jones Indices (KEX 64822). *Scenario:* the index moves across the strike in the last five minutes of trading.
4. **A price at a moment versus a price at any time.** Both venues' crypto contracts use CF Benchmarks indices, but Polymarket US asks about the value at one time (QCEX 63414) while Kalshi asks whether a trimmed one-hour average of the index is above or below the level by a deadline (KEX 52482). *Scenario:* bitcoin trades above the strike at noon and below it at 2:30 PM.
5. **Which release of a revised series.** Polymarket US Treasury par-yield contracts use the figure as first published (QCEX 64955); Kalshi counts revisions published until expiration (KEX 60928). The same split appears for earthquake magnitudes (QCEX 68421 fixes the magnitude 24 hours after the event; KEX 63761 counts later revisions). *Scenario:* the Treasury revises a published yield across the strike.

## Development

```bash
uv sync
uv run ruff check . && uv run ruff format --check . && uv run pytest
```

Tests run offline on synthetic fixtures written for this project.
