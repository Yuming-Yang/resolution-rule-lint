# Review checklist for the author

Every label in `eval/` is a draft (DECISIONS.md, D8). Until these are reviewed, the README marks every evaluation figure as pending review. Order is by importance; times are estimates.

| # | What | File | Size | How to review | Time |
| --- | --- | --- | --- | --- | --- |
| 1 | Test-split field labels | `eval/gold/labels.jsonl` (rows with `"split": "test"`) | 29 filings × 15 fields | Open each filing with `uv run rrlint text KEX:<id> --sections` (or `QCEX:<id>`), read the terms, and correct any field against `eval/gold/GUIDELINES.md`. Do not look at `results/extraction-test.json` first | 2–3 h |
| 2 | Dispute mechanism labels and texts | `eval/disputes/cases.jsonl` | 18 cases with text, 19 excluded | Check each `labels` list against `docs/dispute-cases.md` and the cited source; check that each quoted `text` is what the article prints; check the excluded reasons | 45 min |
| 3 | Real-pair labels | `eval/pairs/labels.jsonl` | 38 pairs (24 same underlying) | For each pair, confirm `same_underlying`, then the six `differs` flags. `uv run rrlint diff QCEX:<pmus> KEX:<kalshi>` shows the extracted fields side by side, but decide from the text | 1–1.5 h |
| 4 | False-alarm judgements | `eval/false-alarms/sample.jsonl` | 50 findings | Mark each `judgement` as `real`, `false_alarm` or `unclear`, and replace `judged_by` | 30–45 min |
| 5 | The five README differences | `README.md`, "Five differences between the venues" | 5 claims | Read both filings for each claim; item 1 (death) is the one most worth checking | 30 min |

Total: about 5–6 hours. Items 1 and 5 matter most: item 1 decides the headline extraction figure, item 5 is what a reader will repeat.

After reviewing, rerun the evaluations (`uv run rrlint eval extraction --split test --reviewed`, `eval disputes`, `eval pairs`, `eval false-alarms`) and replace "pending review" in the README with the new figures.
