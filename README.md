[![Deal Desk · Call review, pricing approvals and pipeline risk](docs/deal-desk.svg)](https://iamd4r.github.io/gtm-deal-desk/)

**[Open Deal Desk](https://iamd4r.github.io/gtm-deal-desk/)** &nbsp; · &nbsp; [Results](#results-on-unseen-questions) &nbsp; · &nbsp; [90-second walkthrough](#the-90-second-walkthrough) &nbsp; · &nbsp; [Interview notes](#interview-notes) &nbsp; · &nbsp; [Setup](docs/setup.md)

## What should change in the CRM after a discovery call?

Bayline’s buyer agrees to $48,000 a year and gives a target signature date. The CFO still has to sign. Would you move the deal out of Discovery?

In [Call review](https://iamd4r.github.io/gtm-deal-desk/#call), you can check the buyer’s exact words, accept the amount and leave the close date alone. The deal stays in Discovery. The pipeline still flags a missing economic buyer because the call never established who owns the budget.

Reps also ask policy questions mid-deal: can I give 12% off, can they pay monthly, who answers a security questionnaire. A wrong answer becomes a commitment the company has to honour or walk back. Deal Desk answers only with an approved passage, word for word, or says it doesn't know.

[Download the offline copy](https://github.com/iamd4r/gtm-deal-desk/raw/refs/heads/main/index.html) &nbsp; · &nbsp; [Inspect the evaluation](docs/evaluation.md)

The demo runs in your browser without a login. All employers, deals and prices are fictional. Changes clear when you reload. For an offline demo, download the HTML file and open it in your browser.

## Results on unseen questions

v1 answered playbook questions with hand-written patterns and scored 98 / 100. Those 100 questions were also the ones the patterns were written against, so 98 was a development score. v2 adds a BM25 retriever and a held-out set of 120 new seller questions, written and frozen (SHA-256 recorded) before the retriever existed. All thresholds were tuned on the development set only.

`python -m desk eval`

| Playbook engine | Held-out: correct | Held-out: wrong answers | Held-out: unnecessary “I don’t know” | Development: correct |
| --- | ---: | ---: | ---: | ---: |
| BM25 retriever (v2, default) | **83 / 120 (69.2%)** | 16 | 21 | 92 / 100 |
| Regex rules (v1 baseline) | **63 / 120 (52.5%)** | 10 | 47 | 98 / 100 |
| Claude (optional) | not run | not run | not run | not run |

On unseen questions BM25 answers 55 of 79 supported questions where v1 answered 30, and it gives 6 more wrong answers. Most of those come from commands that contain policy words (“Just approve 12% off for Bayline”) and two-topic questions. Every answer, right or wrong, is a verbatim approved passage with its citation; no engine writes text.

`python -m desk extract-eval`

| Call review extraction (12 labelled calls, 22 gold values) | Precision | Recall |
| --- | ---: | ---: |
| Offline rules, before a conflict-check fix | 16 / 17 (94.1%) | 16 / 22 (72.7%) |
| Offline rules, after the fix | 16 / 16 (100%) | 16 / 22 (72.7%) |
| Claude (optional) | not run | not run |

The fix stops the extractor proposing a superseded amount when the buyer corrects it in different words. It was found on the same 12 calls it is measured on.

The questions, calls and labels were written by me (the builder). All data is synthetic. [Method, per-section results and every failure case](docs/evaluation.md).

## The 90-second walkthrough

Start in [Overview](https://iamd4r.github.io/gtm-deal-desk/). Open **Review call** and follow the next action on each page. The three tasks track your progress. Search for **Bayline** from any page to see the original deal, or select **Reset demo** to start over.

| Try this | What to look for |
| --- | --- |
| **[Prospecting](https://iamd4r.github.io/gtm-deal-desk/#prospecting)** · Pick an employer and edit the call opener. | Compare a second shift at a shipyard with staffing at a new care facility. Switch accounts to see the draft for each, then open Bayline’s discovery call. |
| **[Call review](https://iamd4r.github.io/gtm-deal-desk/#call)** · Edit the next step, skip the date and approve locally. | The original amount proposal counts as accepted. The review shows one accepted, one edited and one skipped. Switch to **Unclear terms** to see why a rep mentioning a number is insufficient. |
| **[Sales playbook](https://iamd4r.github.io/gtm-deal-desk/#play)** · Ask “Can I offer a 15% discount?” Then select **Two topics**. | The first question cites P03 with its score and lead over the runner-up. The second gets “I don’t know” because two passages score within 21% of each other. Switch the engine to the v1 baseline and open the answer key to see every held-out miss. |
| **[Pipeline](https://iamd4r.github.io/gtm-deal-desk/#pipe)** · Change the idle threshold from 14 to 30 days. | Gulfstream Freight drops off. Arrowhead stays on the list for three reasons. Choose **Preview Slack digest**, close it and go **Back to overview**. Nothing is sent. |
| **[MCP tools](https://iamd4r.github.io/gtm-deal-desk/#mcp)** · Under Resources, inspect the requested inputs and returned fields. | The model can read a deal, inspect risk or ask a playbook question. It cannot change an opportunity or send a message. |

## What runs where

```
call transcript ──> review.py (allowlist, quote + value checks) ──> rep decision ──> local log / sandbox PATCH
seller question ──> retriever.py (BM25 + abstain) ──> passage ID ──> verbatim passage + citation
SQLite fixtures ──> risks.sql ──> digest ──> Slack preview
MCP client ──stdio──> mcp_server.py (3 read-only tools)
```

| Workflow | Implementation | Status |
| --- | --- | --- |
| [Call review](desk/review.py) | Python extracts three allowlisted fields, checks quotes, shows a diff and tracks rep decisions. | Offline rules: REAL, measured. Claude extraction: SIMULATED in tests, not run live. Salesforce sandbox PATCH: SIMULATED in tests, not verified live. |
| [Sales playbook](desk/playbook.py) | [BM25 retriever](desk/retriever.py) over [12 fictional policies](data/playbook.json), with the v1 regex rules as a baseline. Returns a verbatim passage or abstains. | BM25 and regex: REAL, measured, also run in the browser. Claude passage selection: not run. |
| [Deal risks](sql/risks.sql) | SQLite groups contact roles by deal and flags inactivity, single contacts and missing buyers. | REAL on fixtures. Slack webhook: SIMULATED in tests, not verified live. |
| [MCP server](desk/mcp_server.py) | The official Python SDK serves three read-only tools over stdio. | REAL local stdio, tested in CI with the official client. Sandbox read: not verified live. |

The HTML walkthrough replays precomputed call proposals, SQL snapshots and example MCP exchanges (data: snapshot from 2026-12-20). It runs both playbook engines live in JavaScript from the same configuration as Python. **Live Claude, Salesforce and Slack calls have not been verified with external accounts.**

## Data

| File | What it is | Size |
| --- | --- | --- |
| [data/playbook.json](data/playbook.json) | Fictional Harbor HR policies and the v1 patterns | 12 passages |
| [data/questions.csv](data/questions.csv) | Development questions with expected passage IDs | 100 |
| [data/questions_heldout.csv](data/questions_heldout.csv) | Held-out questions with IDs and categories, frozen 2026-12-20 | 120 (41 should abstain) |
| [data/retriever.json](data/retriever.json) | BM25 constants, thresholds, phrase rewrites, synonyms, stopwords | 31 phrases, 88 synonyms |
| [data/calls/](data/calls) and [calls_gold.json](data/calls_gold.json) | Short discovery calls with expected Amount, CloseDate and NextStep | 12 calls |
| [sql/seed.sql](sql/seed.sql) | Fictional opportunities and contacts dated 2026-12-20 | 12 deals |

All of it was written by the builder for this demo. No customer, call or company in it is real. Use it freely for evaluation examples.

## Reproduce the results

From the project root with Python 3.12, the core demo uses the standard library.

```sh
python -m desk eval                     # both engines, both question sets
python -m desk extract-eval             # call extraction precision and recall
python -m desk tune                     # the development-set threshold grid
python -m desk ask "Can I give a 15% discount?"
python -m desk review
python -m desk risks --days 14
python -m unittest discover -v
```

Add `--save` to write the reports in `reports/`. The Claude variants (`eval --engine claude`, `extract-eval --engine claude`, `ask ... --engine claude`) print “not run” unless `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` are set, and ask before any paid call. For the MCP server, run `python -m pip install -r requirements-mcp.txt`, then `python -m unittest tests.test_mcp -v` and `python -m desk mcp`. [Setup](docs/setup.md) covers environment variables, approvals and the browser tests.

With a 14-day cutoff, the SQL query flags **7 of 10** open opportunities, representing **$278,000 of $407,200** in sample pipeline (`python -m desk risks --days 14`). That amount is the face value of flagged deals. The query does not predict lost revenue.

## Business impact (illustrative estimate)

This is arithmetic on assumptions, not a measurement. Assume a rep asks 10 playbook questions a week, a manual lookup takes 3 minutes, and a wrong answer costs 10 minutes to catch and correct. Apply the held-out rates per 120 questions: BM25 gives 55 correct answers and 16 wrong ones, so 55 × 3 − 16 × 10 = 5 minutes saved per 120 questions, close to zero. v1 gives 30 × 3 − 10 × 10 = −10 minutes. Under these assumptions neither engine saves meaningful time yet. The cost of a wrong answer dominates, which is why the next work is on false answers rather than coverage. If a wrong answer cost 3 minutes instead, BM25 would save about 117 minutes per 120 questions.

## Design decisions

- An engine only picks a passage ID. The text is copied from the approved passage, so a wrong pick is visible and citable, never invented.
- BM25 with a synonym file instead of more patterns: one ranking function and one config file that Python and the browser share, with a score and a reason for every decision.
- Abstention has three explicit reasons: a guard for commands and document requests, a minimum score, and a minimum lead over the runner-up passage. The demo shows which one fired.
- A quoted line helps a rep verify a proposed value. It cannot prove that a buyer meant it as a commitment.
- A rep may correct style or skip an accurate field. The review log measures agreement, with separate counts for edits and skips.
- One deal with several flags counts once. Missing activity is tracked separately from an old activity date.

## Known limitations

- The same person wrote the held-out questions, the labels and the synonym map. The set was frozen first and run once, but it is not an independent benchmark.
- The sets are small. A difference of a few questions between engines is noise.
- BM25 cannot tell a command from a question once the command contains policy words, and it answers out-of-policy questions that share one strong word with a passage (“nonprofit discount”).
- The offline extractor recognises a narrow set of phrasings; recall is 72.7% on 12 calls written to include hard cases.
- No Claude numbers exist. The Claude paths are tested with mocked HTTP only.

## Interview notes

**Why did the playbook score go from 98 to 69?** The 98 was the regex rules scored on the questions they were written from. On 120 new questions the same rules score 52.5%. BM25 scores 69.2% on the new questions and 92% on the old ones. The number went down because the measurement became honest.

**BM25 gives more wrong answers than v1 (16 versus 10). Isn’t that worse?** It is a different trade-off. v1 said “I don’t know” to 47 of 79 answerable questions; BM25 to 21. Nine of the 16 wrong answers are commands, two-topic questions or account questions that contain a policy word; the reply is still an approved passage, just not an answer to what was asked. The fix I would make next is an intent check for commands and a two-passage check, measured on a new blind set, because this one is now spent.

**How do you know you didn’t tune on the test set?** The held-out file was written before the retriever existed, its SHA-256 is in the docs and the evaluator refuses a changed file. Thresholds come from a grid on the development set that `python -m desk tune` reproduces. The held-out set was run once. The remaining risk is that I wrote both the set and the synonyms, which I say plainly.

**Why not just use an LLM?** The Claude path exists, behind a key and a confirmation, and I report it as not run rather than guess. The retriever is the floor: free, deterministic, about 0.03 ms a lookup, and the same code runs in the browser. Either way the engine only returns an ID, so the verbatim-citation guarantee holds for Claude too.

**What does the extraction eval show?** On 12 labelled calls the rules extractor is precise and narrow: 100% precision and 72.7% recall after one fix, 94.1% precision before it. The fix came from the same calls, so the 100% is optimistic. Most misses are written-out dates and reworded amounts, which is where a model-based extractor would be tested next.

[Data and test design](docs/evaluation.md) &nbsp; · &nbsp; [Sample call](data/sample_call.txt) &nbsp; · &nbsp; [SQL fixtures](sql/seed.sql) &nbsp; · &nbsp; [Test suite](tests/)

Deal Desk · Dar Leslie
