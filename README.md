# resolution-rule-lint

Lint and compare prediction-market resolution rules, built on public CFTC filings.

Work in progress. The scope, evaluation plan and acceptance criteria are in [SPEC.md](SPEC.md); decisions are in [DECISIONS.md](DECISIONS.md).

## Development

```bash
uv sync
uv run ruff check . && uv run ruff format --check . && uv run pytest
```
