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

## Development

```bash
uv sync
uv run ruff check . && uv run ruff format --check . && uv run pytest
```

Tests run offline on synthetic fixtures written for this project.
