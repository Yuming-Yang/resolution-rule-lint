# SPEC: Resolution Rule Lint

Status: accepted, 2026-11-26. The author accepted the SPEC and the proposal for every decision as written (decisions D1–D10 confirmed 2026-11-26); see the Decisions section and DECISIONS.md. Facts below were checked on 2026-11-26 unless marked otherwise.

## Problem

An event contract is only as good as its resolution rule. Two contracts with the same headline can name different sources, cut off at different times in different time zones, count an event when it happens or only when it is announced, treat revised data differently, or fall back to venue discretion. Traders find out after the fact.

Public reporting in 2024–2026 suggests this is common and costly (sources in [docs/dispute-cases.md](docs/dispute-cases.md), not yet read in full):

- Polymarket had more than 1,150 disputed markets in the first five months of 2026, more than in all of 2025, according to a WSJ analysis as reported by Finance Magnates and others.
- The same event has reportedly settled in opposite directions on Kalshi and Polymarket: the 2024 government shutdown markets and the Cardi B Super Bowl LX halftime markets (February 2026).
- Large disputes turned on one undefined word or one timing clause: "suit" (Zelensky, 2025), "invasion" (Venezuela, 2026), "permanent" (US–Iran peace deal, 2026), sale date versus disclosure date (Strategy bitcoin sale, 2026), and a death carve-out (Kalshi's Khamenei market, 2026).

The dispute-case file lists 35 candidate cases with sources.

Existing tools match contracts across venues by title. No public tool reads the rule text itself and says what is missing or where two rules differ.

## What this project builds

`rrlint`, a rule-based linter and comparator for event-contract resolution rules. No language model is required.

1. **Extract.** Turn rule text into a structured `RuleSpec` (schema below). Every field keeps the character span it came from, so a reader can check each value against the source.
2. **Lint.** Flag missing, vague or risky clauses with a stable rule ID, a severity and the span that triggered it.
3. **Diff.** Compare two `RuleSpec`s field by field, classify the pair as equivalent, materially different or only worded differently, and for each material difference describe a concrete scenario in which the two contracts would settle differently.
4. **Track amendments.** For filed contracts, compare successive versions and report which resolution fields an amendment changed.

The corpus is public regulatory records: the contract terms that Kalshi and Polymarket US file with the CFTC. No prices are collected, and no venue website is scraped.

## Target users and how they use it

| User | Situation | What they run | What they get |
| --- | --- | --- | --- |
| Cross-venue trader | About to hedge "the same event" on two venues | `rrlint diff a.txt b.txt` on the two rule texts they pasted from each venue | A list of material differences, each with a splitting scenario ("an announcement at 11:30 PM ET on the deadline day resolves Yes on A and No on B") |
| Journalist | About to quote a market's odds as "the chance that X happens" | `rrlint check rules.txt --card` | A one-page card in plain English: what the contract actually asks, which source decides, what happens in edge cases, and the ambiguity flags |
| Researcher or commenter on CFTC event-contract policy | Wants evidence about rule quality across venues | The corpus report | Counts such as "share of filed contracts with no time zone on a deadline", "share of amendments that change the payout criterion or source", by venue, category and year |

The tool works on any rule text the user supplies. The repository ships only CFTC-derived records and our own synthetic examples; it never fetches a venue's website. Reaching these users (for example a post on r/Kalshi or a prediction-market newsletter) is a public action and needs the author's approval when the time comes (D10).

## Corpus: CFTC filings

**Where.** CFTC → Industry Oversight → Industry Filings. Two listings matter:

- *Designated Contract Markets – Products* (`/IndustryOversight/IndustryFilings/TradingOrganizationProducts`): initial self-certifications under Regulation 40.2.
- *Product Terms & Conditions (DCM)* (`/IndustryOversight/IndustryFilings/PTCDCMRules`): amendments to existing contracts under Regulation 40.6, many titled "Straightforward amendment to the … Contract".

**Programmatic access.** Both listings accept GET filters (`?Organization=KEX&Category=Event&page=N`), 50 rows per page. Each row links to a detail page, and each detail page links to PDFs under `/filings/orgrules/` or `/filings/ptc/`. No API, bulk download or feed was found on these pages. Plain `curl` worked for listings, detail pages and PDFs.

**Size (listing counts on 2026-11-26).**

| Venue (CFTC code) | Initial certifications | Amendments |
| --- | --- | --- |
| Kalshi (`KEX`) | about 4,280 event filings, June 2021 to November 2026 | 650–700 (14 listing pages) |
| Polymarket US, i.e. QCX LLC (`QCEX`) | 350–400 (8 listing pages) | 50–100 (2 listing pages) |

New filings appear most business days, so the corpus grows continuously.

**Format.** Checked on one Kalshi filing (detail page 61368, the national debt contract) and one Polymarket US filing (68250, JAPAN225 index value):

- **Kalshi.** A cover letter, a concise explanation, and *Appendix A – Contract Terms and Conditions*, a sequence of labelled fields: `Underlying`, `Source Agency`, `<placeholder>` definitions, `Payout Criterion`, `Expiration Date`, `Expiration time`, `Expiration Value`, `Contingencies`, and others. Contracts are templates with placeholders such as `<period>` and `<count>`. Further appendices are confidential and not published. Text extracts cleanly with `pypdf`.
- **Kalshi redlines.** The amendment's redline PDF shows changed text in dark red. Plain text extraction runs deleted and inserted words together (for example "size of the U.S. federal debtTotal Public Debt Outstanding"). The PDF also draws red horizontal lines, some at strike-through height and some at underline height, so deletions and insertions can probably be separated by geometry with `pdfplumber`. This was seen in one filing only.
- **Polymarket US.** Product certifications with headed sections: `Underlying`, `Source`, `Expiration Date and Time`, `Settlement Date and Time`, `Payout Condition`, with sub-clauses on qualifying data, precision, revisions and data source errors. Filed by "QCX LLC d/b/a Polymarket US".

Polymarket US is a separate venue from polymarket.com, the international, UMA-resolved venue where most reported disputes happened. Cross-venue comparison inside the corpus is therefore Kalshi against Polymarket US. polymarket.com rules are covered only through the dispute cases (see D3).

## Rule schema (`RuleSpec`)

Each field is optional, holds a normalized value, and keeps the source span and the ID of the extraction pattern that produced it. "Not stated" is a value distinct from "not extracted".

| Field | Contents | Example of a value |
| --- | --- | --- |
| `question` | Headline or official product name, with placeholders | "Will the national debt become <above/below> <count> in <period>?" |
| `underlying` | The quantity or event measured | "Total Public Debt Outstanding, in dollars" |
| `source.primary` | Named source agency, dataset or publication | U.S. Treasury, Debt to the Penny |
| `source.kind` | `official_data`, `official_statement`, `media_consensus`, `venue_determination`, `oracle_vote`, `other` | `official_data` |
| `source.fallbacks` | Ordered fallbacks if the primary is late, missing or discontinued | none stated |
| `source.binding` | Whether access instructions are part of the binding terms | non-binding ("provided for convenience only") |
| `window.kind` | `point` (one observation) or `range` (any time within a period) | `range` |
| `window.start`, `window.end` | Boundaries, with inclusivity | inclusive of first and last calendar dates |
| `window.timezone` | Explicit time zone of every boundary, or "not stated" | ET |
| `trigger_basis` | `occurs`, `announced`, `reported`, `published_by_source`, `confirmed`, or not stated | `published_by_source` (record date in the dataset) |
| `comparator` | `>`, `>=`, `<`, `<=`, `==`, `between`, with how bounds are treated | `above` → `>` |
| `precision` | Rounding and units | not stated |
| `revisions` | `first_release`, `as_of_expiration`, `final`, `corrections_within_N_days`, or not stated | revisions after expiration ignored |
| `expiration` | Date and time rules, including early expiration on occurrence | earlier of first 10:00 AM ET after occurrence or after last data |
| `contingencies` | No data, delay, cancellation, postponement, death or withdrawal carve-outs, last-traded-price settlement | resolved under Rulebook 7.1 |
| `discretion` | Clauses that let the venue decide or review ("sole discretion", Market Outcome Review) | Rule 7.1 review may be initiated |
| `vague_terms` | Undefined predicates from a curated list (suit, invasion, ban, deal, permanent, ceasefire, perform, approve, launch, strike, …) | none |
| `amendments` | For filed contracts: version chain and which fields each version changed | 2026-06-25: `underlying`, `source.primary`, `window` |

## Lint rules (first catalog)

Severity is `error` (a reasonable reader cannot tell how an edge case settles), `warn` (a known dispute pattern) or `info` (worth showing a trader).

| ID | Check | Motivating case |
| --- | --- | --- |
| RR001 | A date or time boundary has no time zone | Government shutdown cut-offs |
| RR002 | A window boundary does not say inclusive or exclusive | Deadline-day events |
| RR003 | The rule does not say whether the event must occur, be announced, be reported or be confirmed by the deadline | Strategy bitcoin sale (sale before the deadline, 8-K after) |
| RR004 | No named source, or "consensus of credible reporting" with no hierarchy for conflicting reports | Thailand–Cambodia strike, Venezuela election |
| RR005 | A named source with no fallback if it is late, missing or discontinued | Data releases delayed by a shutdown |
| RR006 | A revisable data series with no revision policy | Macro and weather data |
| RR007 | An undefined vague predicate | Suit, invasion, permanent, perform, approved, launch |
| RR008 | Comparator or bound ambiguous (above vs at least, between inclusive or not), or no precision or rounding rule | Threshold contracts |
| RR009 | Venue discretion or review clause present | Informational; shown on the card |
| RR010 | Carve-out or last-traded-price settlement clause (death, withdrawal, cancellation) | Khamenei market |
| RR011 | Access instructions declared non-binding while being the only place the source is specified | Kalshi template wording |
| RR012 | Mention markets: no rule on word forms (plurals, possessives, homophones, compounds) or on which broadcast counts | Kalshi mention markets, "turf" |
| RR013 | Multi-step legal or administrative process with no stated step (passed, signed, enacted, effective, enforced) | TikTok ban, ETH ETF (19b-4 vs S-1) |

The catalog is a starting point; each rule ships with positive and negative test cases.

## Cross-contract comparison

`rrlint diff A B` aligns the two `RuleSpec`s and compares each field.

- **Equivalent:** every resolution-relevant field matches after normalization.
- **Materially different:** at least one field differs in a way that can change the outcome. For each such field, the tool prints a splitting scenario from a template per difference type (time zone, boundary inclusivity, trigger basis, source, comparator, revision policy, carve-out).
- **Worded differently only:** text differs but normalized fields match.
- **Undetermined:** a resolution-relevant field could not be extracted from one side. The tool says which, and never reports "equivalent" in that case.

## Evaluation

The extractor and linter are hand-written rules, so the main risk is tuning them to the examples used for scoring. Each labelled set is split into a development part and a held-out test part before any extraction rule is written; the test part is scored once per release.

1. **Field extraction accuracy.** A gold set of about 60 filings (about 40 Kalshi, about 20 Polymarket US), stratified by category (economics, weather, politics, sports, mentions, crypto, financial) and year. Score per field: exact match after normalization, plus span overlap. Report "not stated" correctness separately, since missing clauses are what the linter cares about.
2. **Dispute recall.** Each case in the dispute set gets a mechanism label, assigned before the linter runs (vague predicate, source hierarchy, trigger basis, time or time zone, revision, carve-out, discretion or clarification, oracle governance, operational error, source manipulation). The first six are in scope for a text linter. Recall = share of in-scope cases for which the linter, run on the rule text in force before the dispute, emits a finding in the labelled category. Out-of-scope cases are reported separately, not hidden.
3. **False alarms.** Findings per filing on a random sample of 200 filings with no known dispute, and the precision of 50 sampled findings as judged by the author. A linter that flags everything would score full recall; this metric keeps that visible.
4. **Equivalence.** About 40 real pairs (Kalshi against Polymarket US contracts on the same underlying, found in M1) labelled equivalent, materially different or worded differently, plus synthetic pairs made by changing one field at a time in a template. Report precision and recall for "materially different" on real and synthetic pairs separately.

**Labels.** Labels are drafted first and the test parts reviewed afterwards. Until that review, numbers computed on test labels are marked "pending review". The extractor is rule-based, so no model both labels and is scored, but the person writing the rules must not see the test labels while writing them. Estimated author time: 4–6 hours.

## Scope

In scope for v1:

- CFTC listing and PDF client for `KEX` and `QCEX`: polite (one request every two seconds), cached, with recorded fixtures for tests.
- Appendix A and Polymarket US section parsers; a generic parser for free text that the user pastes.
- Redline parsing for Kalshi amendments, validated against a direct diff of consecutive versions.
- `RuleSpec`, the lint catalog, `diff`, the plain-English card, JSON and Markdown output.
- Corpus report over a stratified sample (see D7).
- The four evaluations above.

## Non-goals

- No price, volume or order book data from any venue.
- No collection from kalshi.com, polymarket.com or polymarket.us.
- No language model in v1, local or paid (see D4).
- No hosted web service; CLI, library and static report only.
- No other DCMs in v1 (Gemini, ProphetX, Crypto.com and others also file event contracts).
- No judgement on how a disputed market *should* have settled. The tool reports what the text leaves open.
- No legal advice.

## Acceptance criteria

- [x] The CFTC client can list, fetch and cache filings for `KEX` and `QCEX`; tests run offline on recorded fixtures. *Fixtures are synthetic pages in the CFTC layout (D1).*
- [x] The corpus index records filing ID, venue, dates, status, document URLs and a SHA-256 per document.
- [x] Every extracted field carries its source span; a test fails if a span does not reproduce the value. *`tests/test_extract.py` checks spans against the evidence text.*
- [x] Each lint rule has at least one positive and one negative test.
- [x] Redline parsing agrees with a direct diff of consecutive versions on at least 90% of a 20-amendment sample, and the disagreements are listed. *18 of 19 (the sample held 19 redlines); checked against the clean terms filed with each redline instead of the previous version (DECISIONS.md, M1).*
- [x] Extraction accuracy, dispute recall, false-alarm rate and equivalence scores are each produced by one command and reported on the held-out test parts. *All labels pending the author's review.*
- [x] At least 5 real cross-venue differences, each with its splitting scenario, are written up in the README. *Pending review.*
- [x] No raw filing text beyond short quotations is committed (see D1); a test checks the committed data files.
- [x] `uv run pytest` and ruff pass in CI with no network access.
- [x] README: one-sentence problem, demo, results with numbers, design trade-offs, Limitations.

## Milestones

1. **Corpus.** CFTC listing and detail client, PDF text extraction, Appendix A and Polymarket US section splitting, redline parser, corpus index, and a first count of candidate Kalshi–Polymarket US pairs.
2. **Schema and extraction.** `RuleSpec`, deterministic extractors with spans, gold set (dev and test), extraction evaluation.
3. **Lint and diff.** Lint catalog, `check`, `diff`, splitting scenarios, card output; false-alarm and equivalence evaluations.
4. **Disputes and report.** Dispute case set with mechanism labels and rule texts (per D3), recall evaluation, amendment analysis, corpus report, README.

Each milestone is one branch and one PR.

## Dependencies and terms (checked 2026-11-26)

- **cftc.gov robots.txt.** `User-agent: *` is allowed on `/`, with `Content-Signal: search=yes, ai-train=no, use=reference`; `ai-input` is not specified, which by the file's own definitions neither grants nor restricts. Named AI crawlers (ClaudeBot, GPTBot and others) are disallowed. This project uses a plain HTTP client, trains no model, and in v1 feeds no text to a model.
- **CFTC web policy, Copyright section.** Government information on the site is public domain. Documents contributed by companies "may be protected by U.S. and foreign copyright laws", and reproduction beyond fair use needs the copyright owner's permission. So the filings can be read and analysed, but Kalshi's and QCX's filing text is their copyright. This drives D1.
- **Kalshi Data Terms of Use** (`kalshi-public-docs.s3.amazonaws.com/kalshi-data-terms-of-service.pdf`). "Kalshi Data" includes "market descriptions" on kalshi.com. The terms prohibit collecting, compiling, text and data mining and redistributing Kalshi Data "and other Kalshi intellectual property you access via the Website or otherwise", and any machine-learning use. This project does not access kalshi.com. Whether the "or otherwise" wording reaches the same terms obtained from the CFTC is a legal question that this SPEC does not answer (D2). The filings themselves state that each submission is also posted on Kalshi's website.
- **polymarket.com Terms of Use** (effective 11 August 2026; operator Adventure One QSS, Inc.). They prohibit data-mining tools, robots and crawlers, and also "any manual process to monitor or copy any of the material on the Site … without our prior written consent." polymarket.com's robots.txt disallows nothing, but the terms govern. This drives D3.
- **Polymarket US (polymarket.us) terms.** Not read, because the project reads Polymarket US rules only from the CFTC.
- **Dispute case sources.** News articles, blogs and court filings, listed with links. Only our own summaries and links are committed; each claim is attributed to its outlet.

## Cost

Zero. CFTC pages are free, no model is called, and CI uses recorded fixtures. A full download of the Kalshi corpus is about 13,000 requests, about 7 hours at one request every two seconds, and costs nothing but time.

## Risks and limitations known in advance

- **Text is not the whole rule.** Kalshi settles under its Rulebook as well as the contract terms (for example Rule 7.1, Market Outcome Review), and Polymarket's practice includes clarifications and UMA voting. The linter sees only the text it is given.
- **Templates, not instances.** Kalshi files templates with placeholders. A contract's actual date or strike comes from the listing on the venue, which this project does not collect. Time-zone and boundary checks work on the template wording.
- **Pair count unverified.** The number of Kalshi–Polymarket US contracts on the same underlying is not yet known; M1 counts them. If fewer than 20 real pairs exist, the equivalence evaluation leans on synthetic pairs, and the README says so.
- **Redline format seen once.** If redline geometry varies, the fallback is diffing consecutive Appendix A versions.
- **Disputes are reported by secondary sources.** Several case sources are crypto news sites. Case facts are attributed, and weakly sourced cases are marked.
- **A rule linter cannot catch** oracle governance problems, operational settlement errors or manipulation of the source data. These are labelled out of scope in the recall evaluation.

## Decisions (confirmed by the author, 2026-11-26)

Each proposal below was accepted as written. D2 and D3 are risk judgements about third-party terms that the author made and accepted; they are not legal conclusions.

| ID | Decision | Confirmed choice |
| --- | --- | --- |
| D1 | What filing text may be committed | Commit filing IDs, URLs, SHA-256 hashes, extracted field values and quotations of at most one sentence (about 25 words) per field, with a link. Do not commit PDFs or full texts; the client downloads them into a git-ignored cache. Test fixtures are synthetic texts we write in the same layout |
| D2 | Kalshi Data Terms and CFTC copies | Treat CFTC copies as public regulatory records, never touch kalshi.com, and apply D1's quotation limit. The author decides whether this is acceptable, especially if the repository becomes public |
| D3 | polymarket.com rule text for dispute cases | Use only the rule wording quoted in the cited news coverage, kept as a short attributed quotation. Cases without a public quotation are listed but excluded from the recall denominator. Alternative: the author copies rule texts into a git-ignored local file for personal research, which makes the recall figure non-reproducible for others |
| D4 | Optional local model | Leave it out of v1. It would need a model download (author approval) and runs into Kalshi's machine-learning clause. Keep an extractor interface so one can be added later |
| D5 | Public or private | Start private. Unlike projects that store venue prices, this one has no prices and no venue-site collection, so a public release is plausible once D1–D3 are settled; the author decides at the end |
| D6 | Venues | Kalshi and Polymarket US only in v1 |
| D7 | Corpus size | Index all listing rows (metadata only). Download documents for a stratified sample of about 400 filings plus every filing used by the cases, pairs and gold set. A full download is optional and run once |
| D8 | Labelling | Labels are drafted first and the test parts of the gold set, the pair set and the dispute mechanism labels reviewed afterwards (4–6 hours). Until that review, numbers computed on test labels are marked "pending review" |
| D9 | Names | Repository `resolution-rule-lint`, package and CLI `rrlint` |
| D10 | Delivery to users | CLI, Python package installable from GitHub, JSON and Markdown output, and a static HTML corpus report. Any outreach post needs the author's approval |
