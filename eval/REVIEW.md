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

## Minimal review (chosen 2026-12-05)

**Done 2026-12-05.** Item 5: 4 claims confirmed, 1 corrected. Item 1 on the ten sampled filings: 146 of 150 fields confirmed, 3 corrected, 1 left unclear. Conclusions are in [`review/minimal-review-2026-12-05.json`](review/minimal-review-2026-12-05.json); the corrections are applied to `gold/labels.jsonl`, and each reviewed row carries a `review` record. `uv run rrlint eval extraction --split test --reviewed` scores the reviewed rows only.

The full review above is not being done for now. The minimal review covers the two items that matter most, about 1.5 hours:

1. **Item 5, the five README differences** (30 min): every claim, both filings.
2. **Item 1 on a sample of 10 of the 29 test filings** (about 1 hour), reviewed blind as above. The sample was drawn before any review, stratified by venue in proportion to the test split (19 KEX, 10 QCEX), with a fixed seed:

   | Venue | Filings |
   | --- | --- |
   | KEX | 52717, 56427, 64318, 65745, 66962, 67699, 68314 |
   | QCEX | 61305, 61371, 64974 |

   To redraw it:

   ```bash
   python3 -c "import json,random,collections;r=[json.loads(l) for l in open('eval/gold/labels.jsonl')];t=sorted((x['org'],x['filing_id']) for x in r if x['split']=='test');c=collections.Counter(o for o,_ in t);g=random.Random(20261205);print(sorted(sum((g.sample([i for i in t if i[0]==o],round(10*c[o]/len(t))) for o in sorted(c)),[])))"
   ```

In the worksheet, review only these ten filings in item 1 and all of item 5; leave the rest unreviewed. `rrlint review compare` reports them as unreviewed.

After the review, the README reports only what was reviewed:

- extraction accuracy on the ten reviewed test filings, against the reviewed labels, with the sample size stated;
- how many draft field labels the review changed, out of 150;
- the five differences, as confirmed or corrected.

Evaluations that rest on unreviewed labels (dev extraction, the other 19 test filings, disputes, real pairs, false alarms) leave the headline results and are listed separately as draft-label figures. The synthetic edit test needs no labels, since its answers come from the edits, so it stays.

## Review worksheet

`rrlint review sheet` puts the five items above on one offline HTML page, so the filings, the drafts and your conclusions sit side by side. It changes no label file and fills in no conclusion.

```bash
uv run rrlint review sheet            # downloads any missing filing (one request every two seconds)
uv run rrlint review sheet --offline  # cached filings only
```

The page is written to `cache/review/worksheet.html`. It holds filing text, so it stays in the git-ignored cache (D1). Open it in any browser; it needs no network.

Each item shows its ID, the draft value of every field, the question from the table above, the extractor's or linter's output for the same text (with the pattern or rule that produced it), and excerpts of the filing with file name, page and section. Excerpts are keyword matches that help find the clause; they are not a reading of it. "Full text" opens the whole filing at the excerpt.

- **Conclusions.** For each field choose *Confirm draft*, *Correct* (then enter the value) or *Unclear*, and add a note. Nothing is pre-filled. Work is saved in the browser as you go; `j` and `k` move between items.
- **Item 1 is reviewed blind by default.** The extractor's value for a test-split field stays hidden until you record a conclusion on that field, in line with "do not look at `results/extraction-test.json` first". *Show now* reveals it early and the export records that you did. `--hide-engine` sets which sections behave this way (`--hide-engine gold disputes`, or `--hide-engine` alone for none).
- **Export.** *Export JSON* or *Export CSV* saves every field with its draft, your status, value and note, and the SHA-256 of the label files the page was built from. *Import JSON* restores a session in another browser.

Then list where your conclusions depart from the drafts:

```bash
uv run rrlint review compare ~/Downloads/review-<time>.json --out cache/review/differences.md
```

The report counts confirmed, corrected, unclear and unreviewed fields per item type, lists each correction as draft → reviewed value with your note, and warns if the label files changed after the worksheet was built. Apply the corrections to the label files yourself, then rerun the evaluations as above.
