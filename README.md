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

## Development

```bash
uv sync
uv run ruff check . && uv run ruff format --check . && uv run pytest
```

Tests run offline on synthetic fixtures written for this project.
