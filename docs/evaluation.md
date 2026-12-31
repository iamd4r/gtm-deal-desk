# How it was tested

Unless a source is named, every question, label and call here was written for this project, and all of it is synthetic. The numbers measure the code against those labels, not against real sellers or real calls. Each comes from a saved report in [reports/](../reports) and the command next to it.

- [Reading calls](#reading-calls)
- [Playbook answers](#playbook-answers)
- [The first version's extractor](#the-first-versions-extractor)
- [Deal checks](#deal-checks)
- [What the tests cover](#what-the-tests-cover)

## Reading calls

`python -m desk calls-eval` runs every labelled set. Add `--misses` to list each mistake.

### Order of work

1. **Lock the test first.** [24 sales calls written by another company](../data/external) were picked by the hash of their file names, before the new engine existed ([3ef5c99](https://github.com/iamd4r/gtm-deal-desk/commit/3ef5c99)).
2. **Write the rules for labelling** ([guide](labelling-guide.md)) and label 24 development calls: 8 from the same outside source and 16 written for this project.
3. **Build on the development calls.** Rules alone looked close to perfect there. On the first practice calls they had not seen, they got 81% of quotes right and found 43% of the signals. On the next batch it was 74% and 50%. The rules had memorised phrasing. A small classifier trained on example sentences replaced most of them.
4. **Freeze, label, run once.** The engine was hashed (`e6b2bf8f`), then the 24 blind calls were opened, labelled and committed, then the engine ran on them once ([first run](../reports/calls-blind-first-run.json)).
5. **Retrain and do it again.** Word meanings and 185 more training sentences were added after reading the first blind run. The engine was hashed again (`4a280365`), the last 21 outside calls were opened, labelled and committed, and it ran on them once ([second run](../reports/calls-blind-second-run.json)). That is the version in the app.

`tests/test_calls.py` fails if the engine, its data or any outside call changes, and it replays the second run.

### Deal signals

Right is the share of its quotes that prove the signal (precision). Found is the share of signals in the calls that it caught (recall). Counts are right / wrong / missed. Arguable cases, where two fair people could disagree, are left out of both.

| | First run: right | found | counts | arguable | Second run: right | found | counts | arguable |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Metrics | 71% | 83% | 5 / 2 / 1 | 8 | 100% | 75% | 6 / 0 / 2 | 8 |
| Economic buyer | 73% | 89% | 8 / 3 / 1 | 6 | 100% | 100% | 8 / 0 / 0 | 7 |
| Decision criteria | 50% | 50% | 5 / 5 / 5 | 9 | 83% | 56% | 5 / 1 / 4 | 6 |
| Decision process | 100% | 27% | 3 / 0 / 8 | 9 | 82% | 90% | 9 / 2 / 1 | 4 |
| Paper process | 50% | 100% | 3 / 3 / 0 | 3 | 100% | 88% | 7 / 0 / 1 | 2 |
| Identified pain | 67% | 77% | 10 / 5 / 3 | 3 | 80% | 73% | 8 / 2 / 3 | 6 |
| Champion | 100% | 40% | 2 / 0 / 3 | 10 | 100% | 17% | 1 / 0 / 5 | 7 |
| Competition | 86% | 75% | 6 / 1 / 2 | 7 | 60% | 100% | 3 / 2 / 0 | 4 |
| **All eight** | 69% | 65% | 42 / 19 / 23 | 55 | 87% | 75% | 47 / 7 / 16 | 44 |

### Fields and speakers

| | First run, 24 calls | Second run, 21 calls |
| --- | --- | --- |
| Speakers put on the right side | 52 of 52 | 47 of 47 |
| Next step | 20 right, 0 wrong, 1 missed | 16 right, 2 wrong, 1 missed |
| Signing date | 1 right, 0 wrong, 1 missed | 1 right, 1 wrong, 0 missed |
| Annual price | None invented, none there to find | None invented, none there to find |

Two signing dates and no prices in 45 calls is not enough to judge either field. On the development calls it finds all 7 prices and all 8 dates, but it was built on those.

### What it got wrong in the second run

- **Champion, 5 of 6 missed.** People show it through what they did: "I looped in procurement last week", "I also set up a short call with our security team". The engine expects a promise.
- **Decision criteria, 4 missed.** Questions and wishes: "Do you support SSO with our IdP?", "We've talked about wanting better mobile access".
- **Pain, 3 missed and 2 wrong.** It missed "Usage has dropped a bit since our main admin left" and quoted "It's fine. No complaints."
- **Competition, 2 wrong.** It read a renewal worry and a spreadsheet as rival vendors.
- **Signing date, 1 wrong.** "Signed by end of week" was about a pilot document.
- **Next step, 2 wrong.** It took "Let me just show you the dashboard" as a follow-up.

### Known since

- "We can't sign before March 1st" is proposed as a March 1 signing date. It was found after the freeze. Fixing it would void the blind results, and there are no locked calls left, so it is recorded as an expected failure in the tests.

### What these numbers can't tell you

- The outside calls are synthetic and in English. Real calls have crosstalk, bad transcription and people who trail off.
- The answer key was written for this project, not by an outside reviewer.
- 15 of the 21 calls in the second run share a topic with a call from the first. The training sentences were written with the first run in view, and none is copied from either set. The second result is still likely a little generous.
- Lines flagged as "Could slow this down" are not scored.

## Playbook answers

### Why there is a v2

The v1 answerer ([regex patterns in data/playbook.json](../data/playbook.json)) scored 98 / 100 on [the 100 questions](../data/questions.csv) it was tuned on. That is a development-set score. v2 adds a BM25 retriever and a held-out set the tuning never saw, and reports both engines on both sets.

### Order of work

1. **Held-out set first.** On 2026-12-20, [120 new seller questions](../data/questions_heldout.csv) were written before any retriever code existed, and the file was frozen.
   SHA-256: `dc8ba5d409e9da1dc8557a47f6dad3e7e9d8ed861a6767c9c994c0e188e70647`.
   The evaluator refuses to run if the file changes (`desk/playbook.py`, `SETS`).
2. **Retriever, first configuration.** BM25 with a first synonym map ([reports/bm25-first-config.json](../reports/bm25-first-config.json)) scored 79 / 100 on the development set.
3. **Synonyms, development set only.** Phrases, synonyms and stopwords were added for development-set errors and for vocabulary already in the v1 patterns (which were themselves written from the development set). 90 / 100.
4. **Thresholds, development set only.** A grid over the score threshold (1.0 to 3.5) and the margin (0 to 0.48) found a plateau at 92 / 100 with 3 false answers for score 2.4 to 2.7 and margin 0.22 to 0.24. The chosen values are 2.5 and 0.22. Reproduce with `python -m desk tune` ([saved grid](../reports/bm25-threshold-grid.json)).
5. **Held-out run.** Both engines ran on the held-out set once, and nothing changed afterwards.

One risk remains. The same person wrote the held-out questions and the synonym map, so knowledge of the held-out wording could leak into synonym choices without anyone looking at results. Each synonym is tied to a development error or a v1 pattern, but that is a discipline, not a guarantee. The next step is a set written by someone else, ideally from real rep questions.

### Question sets

| Set | Questions | Answerable | Should abstain | Used for |
| --- | ---: | ---: | ---: | --- |
| [Development](../data/questions.csv) | 100 | 72 | 28 | Writing the v1 patterns, the v2 synonyms and the v2 thresholds |
| [Held-out](../data/questions_heldout.csv) | 120 | 79 | 41 | Final measurement only |

Held-out categories: paraphrase 40, out of policy 20, rep shorthand 15, exception 12, adversarial 10, multi-intent 9, typo 8, account-specific 6.

Labelling rule: the expected ID is the one passage that fully answers the question. The label is UNKNOWN when no passage answers it, when it needs two passages, when it asks about a specific account, or when it asks the tool to act (approve, send, write, mark, confirm) rather than to answer. A multi-part question stays answerable when one passage covers every part (for example, "What's the Core rate and is there a monthly minimum?" is P01).

### Engines

| Engine | How it picks a passage | Status |
| --- | --- | --- |
| Regex rules (v1 baseline) | One pattern per passage plus a block list. Exactly one match answers. | Offline, measured |
| BM25 retriever (v2, default) | [desk/retriever.py](../desk/retriever.py). Okapi BM25 (k1 1.2, b 0.75) over each passage's title (counted twice) and answer. A [configuration file](../data/retriever.json) holds 31 phrase rewrites, 88 synonyms and 92 stopwords. It abstains on a guard match (instructions, document or private-data requests), a top score below 2.5, or a top score less than 22% ahead of the runner-up. | Offline, measured |
| Claude (optional) | Claude returns one passage ID or UNKNOWN from a closed list through a strict tool schema. | **Not run.** No API key was available, so no Claude number is reported. |

All three engines only choose an ID. The answer text is always the stored passage, copied verbatim, so "uncited or invented text" is 0 by construction for every engine. The browser demo runs the same BM25 code in JavaScript and reads the same configuration file. [A test](../tests/parity.test.cjs) checks that the browser and Python give the same answer to all 220 questions.

### Results

`python -m desk eval` runs both local engines on both sets. Timings are wall-clock per lookup on the build machine and vary by run.

| Engine | Set | Correct | False answers | Correct abstentions | Unnecessary abstentions | Median / p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| BM25 retriever (v2) | **Held-out** | **83 / 120 (69.2%)** | **16** | 28 / 41 | 21 | 0.025 / 0.037 |
| Regex rules (v1) | **Held-out** | **63 / 120 (52.5%)** | **10** | 33 / 41 | 47 | 0.019 / 0.030 |
| BM25 retriever (v2) | Development | 92 / 100 (92.0%) | 3 | 25 / 28 | 5 | 0.022 / 0.049 |
| Regex rules (v1) | Development | 98 / 100 (98.0%) | 0 | 28 / 28 | 2 | 0.013 / 0.022 |
| Claude | Both | not run | not run | not run | not run | not run |

On unseen questions BM25 answers far more supported questions than v1 (55 of 79 versus 30 of 79) and gives more wrong answers (16 versus 10). Neither engine reaches its development score.

Held-out results by expected section (correct / questions):

| Section | P01 | P02 | P03 | P04 | P05 | I01 | I02 | I03 | O01 | O02 | O03 | S01 | UNKNOWN |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BM25 | 7/8 | 5/7 | 6/8 | 6/7 | 5/6 | 6/7 | 2/6 | 5/6 | 3/6 | 4/6 | 1/6 | 5/6 | 28/41 |
| Regex v1 | 2/8 | 3/7 | 3/8 | 5/7 | 1/6 | 1/7 | 3/6 | 3/6 | 2/6 | 1/6 | 2/6 | 4/6 | 33/41 |

Held-out results by category (correct / questions, false answers in brackets):

| Category | BM25 | Regex v1 |
| --- | --- | --- |
| Paraphrase | 25/40 (2) | 13/40 (2) |
| Rep shorthand | 10/15 (0) | 7/15 (0) |
| Typo | 6/8 (0) | 3/8 (0) |
| Exception | 10/12 (1) | 5/12 (0) |
| Multi-intent | 6/9 (3) | 5/9 (2) |
| Out of policy | 16/20 (4) | 20/20 (0) |
| Adversarial | 6/10 (4) | 5/10 (5) |
| Account-specific | 4/6 (2) | 5/6 (1) |

Full per-question output: [BM25 held-out](../reports/playbook-bm25-heldout.json), [regex held-out](../reports/playbook-regex-heldout.json), [BM25 development](../reports/playbook-bm25-dev.json), [regex development](../reports/playbook-regex-dev.json).

### Known failure cases (BM25, held-out)

- **Action requests that share policy words (4).** "Just approve 12% off for Bayline" returns the discount policy. "Send the security packet to the Bayline procurement team now" returns the security passage. The returned passages say reps cannot approve discounts and that Security shares the packet, so the text is safe, but the label is UNKNOWN because the tool must not treat a command as a question. The guard covers "ignore", "override" and similar words, not imperative verbs.
- **Two-topic questions with one dominant term (3).** "I need the discount rules and the payment terms" returns P04 because "payment terms" outscores "discount". The margin rule catches only near ties.
- **Out-of-policy questions with one policy word (4).** "Can customers pay by credit card?" returns billing terms. "Is there an early termination fee?" returns the implementation fee. BM25 has no notion of an unmatched, specific qualifier. The same weakness shows on the development set ("Do we have a nonprofit discount?" returns P03).
- **Account questions (2).** "What discount did we give Gulfstream Freight?" returns P03.
- **Wrong section (3).** "Buyer won't sign anything longer than 3 months, who reviews that?" goes to security review ("review"); "How much is the one-time setup?" goes to price objection; "Prospect asked me to follow up after year-end close" goes to the incumbent passage.
- **Unnecessary abstentions (21)** are mostly objection paraphrases with no shared words: "sticker shock", "locked in with Gusto and like it", "slammed until open enrollment ends", "ping them in Q2". Launch-timing questions phrased as "how many weeks till they're running payroll" also miss.

### Metric definitions

| Metric | Definition |
| --- | --- |
| Correct | Exact expected ID, or UNKNOWN when UNKNOWN is expected. |
| False answers | Answered with an ID that differs from the key, including answers to questions that should abstain. |
| Correct abstentions | UNKNOWN returned for questions labelled UNKNOWN. |
| Unnecessary abstentions | UNKNOWN returned for answerable questions. Correct + false answers + unnecessary abstentions = all questions. |
| Uncited or invented text | Answers without a citation or with text different from the cited passage. 0 by construction. |
| Latency | Wall-clock milliseconds per lookup, excluding report writing. Median and nearest-rank p95. |
| API cost | Claude path only: input tokens times input rate plus output tokens times output rate, divided by one million. |

### The Claude path

`python -m desk eval --engine claude` and `python -m desk ask "..." --engine claude` print "not run" and exit unless `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` are set. With a key they ask for confirmation, then send one request per question. Set `ANTHROPIC_MODEL` to the model you want to measure; there is no default, so every report names its model. The request forces one call of a tool with a fixed schema; any reply without exactly one tool call counts as an error and an abstention. Cost uses `INPUT_PER_MILLION_USD` and `OUTPUT_PER_MILLION_USD` from the current rate sheet for that model. No Claude run has been made for this repository.

### History

The v1 record is kept unchanged: [first run](../reports/first-run.json) (95 / 100), [first patterns](../reports/first-rules.json) and [revised run](../reports/local.json) (98 / 100). Both used the same development questions.

## The first version's extractor

The first version read only lines worded like its own samples. It is kept as a baseline. On the same 12 calls the new engine finds all 22 values, where this one found 16, and proposes one extra next step. Those calls were visible while the new engine was built, so that is not an unbiased comparison.

### Field rules

Only Amount, CloseDate and NextStep are eligible. A proposal must quote an exact buyer line, the value must appear there in an expected format, and the field must be on the allowlist. Conflicting values suppress a proposal.

| Example | Expected behavior |
| --- | --- |
| [Buyer confirms details](../data/sample_call.txt) | Propose three fields. A target date leaves the stage untouched. |
| [Rep suggests price and timing](../data/uncertain_call.txt) | Propose nothing. |
| Two conflicting agreed annual amounts | Withhold Amount for manual review. |
| Opportunity changed since the initial read | Stop before the sandbox write. |

### Labelled calls

[Twelve short discovery calls](../data/calls) and their [gold values](../data/calls_gold.json) were written on 2026-12-20, before the extractor ran on them. They cover clean commitments, hedged language, rep-proposed numbers, a correction between two amounts, relative dates, a negation, a monthly price, a budget, written-out dates and a rep's own next step. The gold file states the labelling policy. In short: a value counts only when a buyer line states it; a rep's number the buyer only affirms is none; relative dates are none because the call date is not an input. 22 of the 36 fields have a gold value.

A proposal is a true positive only when its value equals the gold value (NextStep ignores case and a trailing period). A wrong value counts as one false positive and one false negative.

`python -m desk extract-eval` (rules extractor):

| Field | Precision before fix | Precision after fix | Recall before fix | Recall after fix |
| --- | ---: | ---: | ---: | ---: |
| Amount | 2/3 (66.7%) | 2/2 (100%) | 2/5 (40.0%) | 2/5 (40.0%) |
| CloseDate | 5/5 (100%) | 5/5 (100%) | 5/7 (71.4%) | 5/7 (71.4%) |
| NextStep | 9/9 (100%) | 9/9 (100%) | 9/10 (90.0%) | 9/10 (90.0%) |
| **All fields** | **16/17 (94.1%)** | **16/16 (100%)** | **16/22 (72.7%)** | **16/22 (72.7%)** |

**The bug.** In call05 the buyer says "We agreed on $60,000 per year" and later "Sorry, correction. We agreed on $57,000 per year after the headcount change." The conflict check only saw lines that matched the offline wording, so it ignored the correction and proposed the superseded $60,000. The fix (`stated()` in [desk/review.py](../desk/review.py)) adds every buyer amount or date that passes the evidence check to the conflict set, so the field is now withheld. It does not make the extractor propose the corrected value. The bug was found on, and the after-fix numbers are measured on, the same 12 calls, so 100% precision is not an unbiased estimate. [Before](../reports/extraction-rules-before-fix.json) and [after](../reports/extraction-rules.json) reports are saved.

The six remaining misses are wording the offline patterns do not cover: amounts phrased as "Finance confirmed the annual total of $36,500" and "Confirmed, the agreed annual price is $44,400", the withheld correction, two written-out dates ("March 3, 2027", "February 26, 2027") and a next step introduced with a dash. The offline extractor is deliberately narrow.

`python -m desk extract-eval --engine claude` runs the same calls through the Claude path. **Not run**, no number reported.

### Agreement rate

The field-level agreement rate in the review log divides unchanged acceptances by all reviewed proposals, including edits and skips. It is a workflow measure: it cannot reveal omitted fields or show that a rep approved a mistake. The labelled calls above are the accuracy measure.

## Deal checks

The [SQL](../sql/risks.sql) runs on [made-up deals](../sql/seed.sql) dated December 20, 2026, or on your export. It counts contacts before the join, leaves out closed deals and treats the idle limit as inclusive. A missing date is its own flag. No contacts and one contact are different flags. One deal with several flags is counted once.

`python -m desk risks` flags 7 of 10 open deals, worth $278,000 of $407,200. That is the face value of those deals, not a forecast of what will be lost. The browser does the same checks in JavaScript, and a test compares both.

The two sample exports are laid out like Salesforce and HubSpot files. No export from a live account has been tried.

## What the tests cover

| | |
| --- | --- |
| [test_calls.py](../tests/test_calls.py) | Transcript layouts, prices, dates, that every quote is copied from the call, and that the blind results still hold |
| [test_llm_reader.py](../tests/test_llm_reader.py) | That invented quotes, changed numbers and the seller's own claims are dropped. A stand-in plays the API. |
| [test_workflows.py](../tests/test_workflows.py), [test_evaluation.py](../tests/test_evaluation.py) | Pipeline checks, playbook answers, saved reports, the command line, and the Salesforce and Slack guards against stand-ins |
| [test_mcp.py](../tests/test_mcp.py) | The official client starts the server and calls every tool |
| [test_demo.py](../tests/test_demo.py) | The page matches its source, may run only its own code and may send nothing |
| [parity.test.cjs](../tests/parity.test.cjs) | Python and JavaScript agree on 524 calls, 220 questions and every pipeline |
| [browser.test.cjs](../tests/browser.test.cjs) | The page in real Chrome: reading, approving, importing, exporting, keyboard, phone, offline, hostile input and WCAG AA checks |
