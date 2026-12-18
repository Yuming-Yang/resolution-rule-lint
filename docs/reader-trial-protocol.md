# Reader trial protocol: revision demo

**Status: no reader trial has been run.** Zero sessions have been held, and this file holds no observations, quotations or results. It is a blank protocol for future sessions with real readers. Record only what a reader actually said or did; leave a field empty if nothing was observed.

## What is tested

The revision demo (`examples/revision-demo/`) shows two contracts on the same question. One settles on the first published figure, the other on the latest figure shown at expiration. The trial asks whether a reader who has not seen the project can:

1. predict from the two rule texts that the contracts can settle differently, and
2. follow the page without losing track of which time (publication, revision, cutoff) or which source a record refers to.

It does not test `rrlint` extraction accuracy, and a handful of sessions will not support any numerical claim.

## Before the session

| Item | Record |
| --- | --- |
| Session ID | |
| Date | |
| Observer | |
| Commit of the demo page shown | |
| Reader's background (trader, journalist, researcher, other) | |
| Has the reader seen this repository or the demo before? | |
| Consent to take notes, and to quote (yes / no / anonymised only) | |

Setup:

- Open the committed `index.html` from the recorded commit; it makes no network requests.
- Have `first-release.txt` and `latest-before-expiry.txt` ready to show on their own, without the page.
- The observer does not explain the page, the rules or the expected answer until the debrief. If the reader asks, answer "what would you expect?" and note the question.

## Part 1: prediction, before the page is shown

Show only the two rule texts and state the default scenario: the first published value is 4.9, and the source revises it to 5.1 before expiration. The reader must not see the page or touch any control yet.

| Question | Reader's answer, verbatim | Seconds to answer |
| --- | --- | --- |
| How does the first-release contract settle: Yes, No, or can't tell? | | |
| How does the latest-before-expiry contract settle: Yes, No, or can't tell? | | |
| Which words in each text decided your answer? | | |
| How sure are you (1 to 5)? | | |

Do not correct the prediction.

## Part 2: using the page

Show the page in its default state and ask the reader to think aloud. Give the tasks one at a time, in this order. For each, write down the step number, what the reader did and what they said.

| Step | Task given to the reader | Outcome the reader expected | Outcome the page showed | Confusion (see codes) | Notes, verbatim where possible |
| --- | --- | --- | --- | --- | --- |
| 2.1 | Find the two outcomes for the default scenario under "Outcomes". Do they match your prediction? | | | | |
| 2.2 | Point to the record each contract uses under "Event stream and selected observations". | | | | |
| 2.3 | Move "Revision published" to after the cutoff. Say what you expect first. | | | | |
| 2.4 | Move "Revised value" below the strike. Say what you expect first. | | | | |
| 2.5 | Move "Cutoff (expiration)" so the revision falls exactly on it. Say what you expect first. | | | | |
| 2.6 | Change "Source named on the records". Say what you expect first. | | | | |
| 2.7 | Change "Time zone on the revision". Say what you expect first. | | | | |
| 2.8 | Explain in one sentence why the two contracts split or agree in the current state. | | | | |

Confusion codes. Record the exact step where each first occurs, and again each time it recurs:

| Code | Meaning |
| --- | --- |
| T1 | Mixes up when a figure was published with the period it describes |
| T2 | Mixes up the revision time with the cutoff |
| T3 | Unsure whether a record at the exact cutoff counts |
| T4 | Misreads or ignores the time zone |
| S1 | Unsure which source a record comes from |
| S2 | Reads the revision as coming from a different source than the first release |
| U1 | Does not understand why an outcome is "Unknown" |
| O | Other; describe in the notes |

If no confusion occurs at a step, write "none". Do not infer confusion from silence; ask "what are you looking at?" and record the answer.

## Part 3: debrief

Ask after the tasks, in this order. Record answers verbatim.

| Question | Reader's answer |
| --- | --- |
| In your own words, what is the difference between the two contracts? | |
| Was your first prediction right? If not, what did you miss in the text? | |
| At which point were you least sure what the page was showing? | |
| Was any time on the page unclear (publication, revision, cutoff)? Which one? | |
| Was it clear where each figure came from? | |
| What would you change on the page? | |
| Anything else? | |

Only now may the observer explain the page and answer open questions.

## After the session

- Save the filled-in copy as `docs/reader-trials/<session-id>.md`. Keep the reader anonymous unless they agreed otherwise.
- Mark every quotation as verbatim or paraphrased. Do not tidy quotations.
- Do not add a summary across sessions until at least one session exists; a summary must list the session IDs it draws on.

## Left for the author to decide

- How many readers, and how they are recruited.
- Whether sessions are recorded.
- What result, if any, would lead to a change in the demo.
