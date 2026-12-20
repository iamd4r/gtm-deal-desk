[![Deal Desk · Call review, pricing approvals and pipeline risk](docs/deal-desk.svg)](https://iamd4r.github.io/gtm-deal-desk/)

**[Open Deal Desk](https://iamd4r.github.io/gtm-deal-desk/)** &nbsp; · &nbsp; [90-second walkthrough](#the-90-second-walkthrough) &nbsp; · &nbsp; [Test results](#what-changed-after-testing) &nbsp; · &nbsp; [Setup](docs/setup.md)

## What should change in the CRM after a discovery call?

Bayline’s buyer agrees to $48,000 a year and gives a target signature date. The CFO still has to sign. Would you move the deal out of Discovery?

In [Call review](https://iamd4r.github.io/gtm-deal-desk/#call), you can check the buyer’s exact words, accept the amount and leave the close date alone. The deal stays in Discovery. The pipeline still flags a missing economic buyer because the call never established who owns the budget.

[Download the offline copy](https://github.com/iamd4r/gtm-deal-desk/raw/refs/heads/main/index.html) &nbsp; · &nbsp; [Inspect the evaluation](docs/evaluation.md)

The demo runs in your browser without a login. All employers, deals and prices are fictional. Changes clear when you reload. For an offline demo, download the HTML file and open it in your browser.

## The 90-second walkthrough

Start in [Overview](https://iamd4r.github.io/gtm-deal-desk/). Open **Review call** and follow the next action on each page. The three tasks track your progress. Search for **Bayline** from any page to see the original deal, or select **Reset demo** to start over.

| Try this | What to look for |
| --- | --- |
| **[Prospecting](https://iamd4r.github.io/gtm-deal-desk/#prospecting)** · Pick an employer and edit the call opener. | Compare a second shift at a shipyard with staffing at a new care facility. Switch accounts to see the draft for each, then open Bayline’s discovery call. |
| **[Call review](https://iamd4r.github.io/gtm-deal-desk/#call)** · Edit the next step, skip the date and approve locally. | The original amount proposal counts as accepted. The review shows one accepted, one edited and one skipped. Switch to **Unclear terms** to see why a rep mentioning a number is insufficient. |
| **[Sales playbook](https://iamd4r.github.io/gtm-deal-desk/#play)** · Ask “Can I offer a 15% discount?” Then try a nonprofit discount. | The first question cites section P03. The second gets an explicit “I don’t know” because the fictional policy has no nonprofit terms. |
| **[Pipeline](https://iamd4r.github.io/gtm-deal-desk/#pipe)** · Change the idle threshold from 14 to 30 days. | Gulfstream Freight drops off. Arrowhead stays on the list for three reasons. Choose **Preview Slack digest**, close it and go **Back to overview**. Nothing is sent. |
| **[MCP tools](https://iamd4r.github.io/gtm-deal-desk/#mcp)** · Under Resources, inspect the requested inputs and returned fields. | The model can read a deal, inspect risk or ask a playbook question. It cannot change an opportunity or send a message. |

## What runs where

| Workflow | Implementation | Optional connection |
| --- | --- | --- |
| [Meeting notes](desk/review.py) | Python extracts three allowlisted fields, checks quotes, shows a diff and tracks rep decisions. | Claude can propose fields. An explicit rep confirmation allows a conditional Salesforce sandbox update. |
| [Sales playbook](desk/playbook.py) | A source selector returns a verbatim passage from [12 fictional policies](data/playbook.json) or abstains. | Claude can select a passage ID. The evaluation records token-based estimated cost and latency. |
| [Deal risks](sql/risks.sql) | SQLite groups contact roles by deal and flags inactivity, single contacts and missing buyers. | An optional Slack webhook sends the reviewed sample digest. |
| [MCP server](desk/mcp_server.py) | The official Python SDK serves three read-only tools over stdio. | A Claude MCP client can read one opt-in sandbox opportunity. The other tools use local fixtures. |

The HTML walkthrough replays precomputed Python call proposals, SQL snapshots and example MCP exchanges. It runs the playbook matching rules in JavaScript. Use the Python commands below for fresh processing. **Live Claude, Salesforce and Slack calls have not been verified with external accounts.**

## Reproduce the results

From the project root with Python 3.12, the core demo uses the standard library.

```sh
python -m desk review
python -m desk metrics
python -m desk ask "Can I give a 15% discount?"
python -m desk eval
python -m desk risks --days 14
python -m unittest discover -v
```

For the optional MCP server and its client test, run the following in a virtual environment.

```sh
python -m pip install -r requirements-mcp.txt
python -m unittest tests.test_mcp -v
python -m desk mcp
```

[Adapter setup and Claude configuration](docs/setup.md) covers environment variables, explicit approvals, sample transcripts and running the browser logic tests.

## What changed after testing

| Local playbook test | First run | After tuning |
| --- | ---: | ---: |
| Correct passage or correct abstention | 95 / 100 | 98 / 100 |
| Correct abstentions on unsupported questions | 27 / 28 | 28 / 28 |
| Incorrect answers given | 1 | 0 |
| Unnecessary abstentions | 4 | 2 |

The matcher initially treated a request for an actual SOC 2 report as a question about how to request one. I added a rule for document requests and covered two missing pricing phrases. Both runs use the **same synthetic development set**. A fresh set of seller questions is needed to estimate performance on unseen inputs.

With a 14-day cutoff, the SQL query flags **7 of 10** open opportunities, representing **$278,000 of $407,200** in sample pipeline. That amount is the face value of flagged deals. The query does not predict lost revenue.

## Design decisions

- A quoted line helps a rep verify a proposed value. It cannot prove that a buyer meant it as a commitment.
- A rep may correct style or skip an accurate field. The review log measures agreement, with separate counts for edits and skips.
- An answer can be fully cited and still be irrelevant. The evaluation separates source selection errors from invented answer text.
- One deal with several flags counts once. Missing activity is tracked separately from an old activity date.

[Data and test design](docs/evaluation.md) &nbsp; · &nbsp; [Sample call](data/sample_call.txt) &nbsp; · &nbsp; [SQL fixtures](sql/seed.sql) &nbsp; · &nbsp; [Test suite](tests/)

Deal Desk · Dar Leslie
