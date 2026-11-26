# Labelling guidelines for the extraction gold set

One JSON object per filing in `labels.jsonl`, keyed by `org` and `filing_id`. Labels describe what the **contract terms text** says: Kalshi's Appendix A, or the Polymarket US product certification from "Terms & Conditions" onward. Cover letters and the "concise explanation" are ignored. Rulebook rules referred to by number (for example Kalshi Rule 7.1) are not read; only the reference counts.

`"not_stated"` means the terms were read and say nothing on the point. Each label is the reading of a careful trader, not of the venue's intent.

| Field | Values | Label it as… |
| --- | --- | --- |
| `source_primary` | short name, lower case | The named source agency or primary source, as an organisation or dataset name ("national weather service", "u.s. bureau of labor statistics", "chainlink"). `"not_stated"` if none is named. If the exchange itself is named as the source agency but a data source is also named, give the data source |
| `source_kind` | `official_data`, `official_statement`, `media_consensus`, `venue_determination`, `oracle_vote`, `other` | What decides the outcome. Government or industry datasets and indices are `official_data`; announcements, press releases, filings or certified results are `official_statement`; "credible reporting" or a list of news outlets is `media_consensus`; sports results from a league or score provider are `official_data` |
| `source_fallbacks` | `stated`, `not_stated` | `stated` if the terms name more than one source, a backup source or a source hierarchy, or allow the exchange to substitute sources |
| `source_order` | `hierarchical`, `not_stated` | `hierarchical` if, when several sources are named, the terms say which one prevails ("in hierarchical order", "primary … secondary"). `not_stated` otherwise, including when only one source is named |
| `source_binding` | `non_binding_instructions`, `not_stated` | `non_binding_instructions` if access instructions are declared non-binding or "for convenience only" |
| `window_inclusive` | `stated`, `not_stated` | `stated` if the terms say explicitly whether the boundaries of the observation period are included ("on or before", "inclusive of the first and last calendar dates", "'before' excludes the specified date"). A bare "before <date>" or "between Issuance and <date>" is `not_stated` |
| `timezone` | list of `ET`, `CT`, `MT`, `PT`, `UTC`, `JST`, `local`, … | Every time zone named anywhere in the terms for a deadline, observation or expiration time. `[]` if none is named |
| `unzoned_time` | `yes`, `no` | `yes` if some clock time or time placeholder that decides the outcome (an observation or deadline time, not only the expiration time) is given with no time zone, e.g. "before <time> on <date>" with no zone for `<time>` |
| `trigger_basis` | list of `occurs`, `announced`, `reported`, `published_by_source`, `confirmed`, or `not_stated` | What must happen by the deadline for "Yes": the event itself, an announcement of it, media reports, publication of a data value, or confirmation by a named authority. Data contracts settled on a published value are `published_by_source` |
| `comparator` | list of `>`, `>=`, `<`, `<=`, `==`, `between`, or `[]` | Comparisons offered by the payout criterion, including template alternatives such as `<above/below/between>`. `[]` for contracts with no numeric threshold |
| `revisions` | `first_release`, `as_of_expiration`, `final`, `corrections_window`, `not_stated` | How later revisions of the source value are treated. "Revisions after Expiration will not be accounted for" is `as_of_expiration`. `not_stated` if the terms say nothing |
| `early_expiration` | `yes`, `not_stated` | `yes` if the contract can expire before its scheduled date when the event occurs ("the sooner of … following the occurrence") |
| `carve_out` | list of `death`, `cancellation`, `postponement`, `last_traded_price`, `void`, or `not_stated` | Special settlement rules for named contingencies: death or incapacity of a person, cancellation or postponement of the event, settlement at last traded price or fair value, or voiding |
| `discretion` | `stated`, `not_stated` | `stated` if the exchange may review, override, adjust or decide the outcome at its discretion (Market Outcome Review, "sole discretion", "may adjust the Expiration Date") |
| `vague_terms` | list of words | Predicates in the question or payout criterion whose meaning decides the outcome and that the terms do not define (for example "perform", "suit", "invasion", "announce a deal"). Placeholders and defined terms are not vague. `[]` if none |

Labels are drafts, to be reviewed for the `test` split (DECISIONS.md, D8). Until reviewed, every number computed from test labels is marked "pending review".
