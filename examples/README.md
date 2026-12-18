# Examples

Synthetic rules written for this project to show `rrlint`. They paraphrase the shape of publicly reported disputes (docs/dispute-cases.md); they are not any venue's text.

- `suit.txt`: an undefined predicate, a media-consensus source and a date window with no time zone (compare case 1).
- `revision-demo/`: an offline page comparing two contracts on the same question, one settling on the first published figure and one on the latest figure shown at expiration. See below.

## Revision demo

```bash
uv run python examples/revision-demo/build.py --open
```

This writes `examples/revision-demo/index.html` and opens it; the committed copy can also be opened directly. The page is one file with no network requests.

The default scenario has a strict threshold (above 5), a first release of 4.9 and a revision to 5.1 before expiration: the first-release contract settles No and the other settles Yes. The controls move the revision in time and value, move the cutoff, drop the source from the records, and drop the time zone from the revision. The page shows which record each contract selects, the evidence span behind each extracted field, both outcomes and why they split or agree.

How it is built:

- The field values, pattern IDs, spans and the comparison shown on the page are the output of `rrlint.extract.extract` and `rrlint.diff.diff` on `first-release.txt` and `latest-before-expiry.txt`.
- `build.py` applies those fields to a synthetic event stream for every position of the controls and stores the results in the page. That step is demo code, not part of `rrlint`, which does not settle contracts.
- The outcome is Unknown when the fields or the stream do not decide it: a record at the exact cutoff when the rule does not say whether the boundary counts, a record that names no source, a timestamp with no zone that could fall on either side of the cutoff, or a rule the demo does not support.
- The strike and the cutoff instant are scenario inputs, because `rrlint` does not extract a strike or parse the expiration text. The page lists every assumption.

`tests/test_revision_demo.py` checks these cases and that the committed page matches a fresh build.
