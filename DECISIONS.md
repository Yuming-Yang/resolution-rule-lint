# Decisions

Each entry gives the decision, the date, why, and what was rejected. Newest last.

## 2026-11-26: SPEC accepted; D1–D10 as proposed

The author accepted the SPEC and every proposal in its Decisions table as written (decisions D1–D10 confirmed 2026-11-26).

- **D1, filing text in the repository.** Filing IDs, URLs, SHA-256 hashes, extracted field values and quotations of at most one sentence (about 25 words) per field, with a link. No PDFs or full texts; the client downloads them into a git-ignored cache. Test fixtures are synthetic texts written for this project in the same layout as the filings.
  - *Why:* the CFTC web policy says company-submitted documents may be copyrighted and that reproduction beyond fair use needs the owner's permission. Analysis plus short quotation stays inside that line; republishing the corpus would not.
  - *Rejected:* committing the PDFs, which would make the repository a mirror of Kalshi's and QCX's text.
- **D2, Kalshi Data Terms and CFTC copies.** CFTC copies are treated as public regulatory records; kalshi.com is never accessed; D1's quotation limit applies.
  - *This is a risk judgement the author accepted, not a legal conclusion.* Kalshi's Data Terms reach "Kalshi Data and other Kalshi intellectual property you access via the Website or otherwise" and forbid compiling and text and data mining. Whether "or otherwise" covers the same text filed with a federal regulator is not settled here. The author accepted the residual risk on 2026-11-26, including for a possible public release later.
- **D3, polymarket.com rule text.** Only rule wording already quoted in the cited news coverage is used, as a short attributed quotation. Cases with no public quotation are listed but excluded from the recall denominator.
  - *This is a risk judgement the author accepted.* polymarket.com's terms forbid copying site material even by a manual process without consent. Re-quoting a sentence that a news outlet already published, with attribution, is the narrowest use that still lets those cases be evaluated.
  - *Rejected:* the author pasting rule texts into a local file. It would make the recall figure impossible for others to reproduce.
- **D4, local model.** Not in v1. The extractor keeps an interface so one can be added later. *Why:* a model download needs separate approval, and Kalshi's terms forbid machine-learning use of its data.
- **D5, visibility.** Private for now. The author decides on a public release at the end.
- **D6, venues.** Kalshi (`KEX`) and Polymarket US (`QCEX`) only.
- **D7, corpus size.** All listing rows are indexed as metadata. Documents are downloaded for a stratified sample of about 400 filings plus the filings used by the cases, pairs and gold set, at no more than one request every two seconds. The full download (about 13,000 requests, about 7 hours) is not run.
- **D8, labelling.** Labels are drafted first and the test parts reviewed afterwards. Until that review, numbers computed on test labels are marked "pending review" and are not used for README conclusions.
- **D9, names.** Repository `resolution-rule-lint`; package and CLI `rrlint`.
- **D10, delivery.** CLI, a Python package installable from GitHub, JSON and Markdown output, and a static HTML corpus report. Any outreach post needs the author's approval.

## 2026-11-26: M1 corpus choices

- **No API, so listings are read as HTML.** The CFTC filing listings accept GET filters (`Organization`, `Category`, `page`), which is enough. The client sends a descriptive User-Agent with no personal details, waits at least two seconds between network requests, and caches every response, so re-running a command costs no requests. Indexing all four listings once takes 110 requests (220 with both sort orders); the 400-filing sample took about 790 more.
- **Many filings have no public terms.** 53 of the 400 sampled filings link only a confidentiality request or no document at all; 37 of the 80 sampled Polymarket US product filings are in this group. They stay in the index and are skipped for extraction.
- **The default listing order skips filings.** Read in the default order (date, newest first), the 86 Kalshi product pages held 4,281 rows but only 4,163 distinct filing IDs: 118 rows appeared on two neighbouring pages, so 118 other filings never appeared. Many filings share a date and the site does not order ties consistently from one page request to the next. Sorted by title, the same pages give 4,281 distinct IDs. The index now reads each listing sorted by title and also in the default order, and keeps the union. The sample was redrawn from the corrected index; 11 of its 400 filings changed, and the documents already downloaded for the dropped ones are kept in `documents.jsonl`.
- **Which documents are downloaded.** Only the terms and the redline. Cover letters restate the submission and confidentiality requests carry no terms. A document is classified by its link title.
- **Redline validation changed from the SPEC wording.** The SPEC said to validate redline parsing against "a direct diff of consecutive versions". Each amendment already files the clean new terms next to the redline, so the check compares the redline's reconstructed new version with that clean document, and requires deleted words to lower the match. This tests the same thing (that deletions and insertions are told apart) without having to find the previous filing of the same contract, which the listing does not link.
- **Three redline styles.** Seen in the sample: red text with a red strike-through or underline (most 2024–2026 filings), purple text with thin filled rectangles as underlines (2021–2022), and red insertions with no underline plus black strike-throughs. The parser treats any coloured text other than the green letterhead as changed, any rule crossing the middle of a glyph as a deletion, and coloured text with an underline or with no rule as an insertion.
- **Scanned filings are not OCR'd.** A few early Kalshi filings have no text layer. They are counted and skipped; OCR would add a dependency and an error source for a small share of the corpus.

## 2026-11-26: M2 extraction and gold set

- **Rules, not a model.** Every field is a regular expression with an ID and a span. This keeps D4 (no model in v1) and makes each value checkable against its evidence.
- **Order of work, to keep the test score honest.** The gold set and its dev/test split were committed before any rule (38fa03a). Dev labels came next, then the rules, tuned on dev only and frozen (12b68c3), then the test labels, drafted without running the extractor on test filings (bd4ee24), then the test score. The same agent drafted the labels and wrote the rules, so the split does not remove every bias; the author's review of the test labels is the remaining check.
- **Labels changed while labelling.** Fallback sources and source order became separate fields; window inclusivity became stated / not stated; `unzoned_time` was added. "Revisions after expiration are ignored" and "corrections within a window count" turned out to be the same rule in these filings and were merged into `latest_before_expiration`.
- **Six dev labels corrected.** Where the extractor disagreed with a dev label, the text was read again; six labels were wrong and were fixed. Test labels have not been adjudicated against the extractor, on purpose.
- **Dev labels from an evidence view, test labels from the full text.** For speed, dev labels were drafted from sentences containing resolution keywords. That could make dev labels agree with a keyword extractor, so test labels were drafted from the full terms (the first 4,000–6,000 characters read in full, the rest searched by clause type).
- **Result.** Dev 97.4%, test 87.6% (pending review). No rule was changed after the test score was seen.

## 2026-11-26: M3 lint, diff and their evaluations

- **Core fields make a pair undetermined.** If both rules are silent on the source or on the trigger, `diff` says undetermined rather than equivalent. Two rules that are both silent are not the same rule.
- **Real pairs are labelled at six fields, not all.** For each Kalshi / Polymarket US pair the label says whether the two share an underlying and, if so, whether they differ on source, trigger, time zone, comparator, revisions and carve-outs. 38 topic-matched pairs had public terms on both sides; 14 turned out not to share an underlying (for example "ADP" meaning the payroll report on one venue and fantasy-football draft position on the other) and are excluded from scoring. The SPEC asked for about 40 pairs; 24 were scorable.
- **Real pairs only show differences.** All 24 scorable pairs differ on at least one field, so the verdict-level score is uninformative and the per-field score is reported instead.
- **Synthetic edits test robustness, not venues.** They are generated by this project's code.
- **False-alarm precision is a draft.** The 50 sampled findings carry draft judgements against the text, pending review. RR010 findings (special settlement clauses) are true by construction once the clause is found, so precision is also reported without them.

## 2026-11-26: M4 disputes, amendments and report

- **Rule text for dispute cases (D3 applied).** Kalshi cases use the CFTC filing in force before the dispute; where the exact market's filing could not be identified, the generic template is used and the case notes say so (case 21, Khamenei, uses the 2025 leave-office template). polymarket.com cases use only wording quoted in news coverage, capped at 60 words. 18 cases have text; 19 are listed as unavailable or out of scope, each with the reason.
- **Mechanism labels came before the linter run** on these texts. But several words in the vague-term list were chosen in M2 from these same disputes, so vague-predicate recall is partly by construction; the README reports recall without those matches too.
- **Recall on short texts is not informative.** Titles and fragments trigger almost every rule. The README leads with recall on full filings (4 of 6) rather than the overall 16 of 18.
- **No rule was changed after the recall result.** Two misses (cases 26 and 29) and an extraction slip on case 21 (the source list after "<leader>," is cut) are left as they are.
- **Report scope.** `rrlint report` describes the downloaded filings only: the stratified sample plus filings used by the evaluations. The share figures are linter findings, not hand-checked facts.

## 2026-12-05: minimal label review

- **D8 applied to a sample.** The full review in `eval/REVIEW.md` (about 5–6 hours) was replaced by a minimal one: the five README differences, and 10 of the 29 test filings drawn by venue with seed 20261205 before any review. The README headline uses only what this covers; every other evaluation is listed as a draft-label figure.
- **Blind to the extractor.** Each field was decided from the terms text and `eval/gold/GUIDELINES.md` before the extractor's value was looked at. Two of the three corrections nevertheless moved a label to the extractor's value; the README says so.
- **Not an independent annotation.** The review is a second reading of the same guidelines. It can catch misreadings and omissions, not a consistent misreading of a field, so no agreement figure is reported.
- **Unclear fields are not scored.** QCEX 61305's `comparator` depends on an example in the terms (`4+` VEI) rather than a stated operator. It was left unclear, recorded in the row's `review` field, and `--reviewed` skips it.
- **Conclusions are committed.** `eval/review/minimal-review-2026-12-05.json` holds every conclusion with the clause it rests on; it contains no filing text beyond short quotations.
