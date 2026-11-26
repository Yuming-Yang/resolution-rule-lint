# Decisions

Each entry gives the decision, the date, why, and what was rejected. Newest last.

## 2026-11-26: SPEC accepted; D1–D10 as proposed

The author accepted the SPEC and every proposal in its Decisions table ("全部按默认").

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
- **D8, labelling.** Labels are drafted first and the test parts reviewed afterwards. Numbers computed on unreviewed test labels are marked "pending review" and are not used for README conclusions.
- **D9, names.** Repository `resolution-rule-lint`; package and CLI `rrlint`.
- **D10, delivery.** CLI, a Python package installable from GitHub, JSON and Markdown output, and a static HTML corpus report. Any outreach post needs the author's approval.
