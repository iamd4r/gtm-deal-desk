<p align="center"><a href="https://iamd4r.github.io/gtm-deal-desk/"><img src="docs/tour.gif" width="100%" alt="Deal Desk reads a sales call, ties each CRM update to the sentence the buyer said, and updates the pipeline when the rep approves"></a></p>

# Deal Desk

**Paste a sales call. Get CRM updates you can prove.**

[**Open the app**](https://iamd4r.github.io/gtm-deal-desk/) (no login, nothing to install)

[![Tests](https://github.com/iamd4r/gtm-deal-desk/actions/workflows/tests.yml/badge.svg)](https://github.com/iamd4r/gtm-deal-desk/actions/workflows/tests.yml)
[![Live site](https://github.com/iamd4r/gtm-deal-desk/actions/workflows/live.yml/badge.svg)](https://github.com/iamd4r/gtm-deal-desk/actions/workflows/live.yml)

After every call, a rep has to update the amount, the close date and the next step, and remember who said what. Most of it gets typed from memory.

Deal Desk reads the transcript and proposes those updates. Each one is tied to the sentence the buyer said. If only the rep said it, it doesn't get proposed. Nothing changes until you approve it.

It all runs in your browser. There is no server, and the page's own security policy blocks every background request.

## Try it in a minute

1. [Open the app](https://iamd4r.github.io/gtm-deal-desk/). A sample call is loaded, with a line from each update to the words that prove it.
2. Click **Approve 3 updates**. The deal now closes in four weeks but is still in Discovery, and Deal Desk says so. Move the stage to Negotiation.
3. Open **Pipeline**. It went from 7 problem deals to 6.
4. Click **Read a call** and paste one of your own, or import a Salesforce or HubSpot export under **Pipeline**.

## What it does

| | |
| --- | --- |
| **Call** | Reads transcripts laid out like Gong, Zoom, Teams, Otter, caption files or plain notes. Finds the agreed price, the signing day and the next step. Checks the call against MEDDICC, quotes the proof, and gives you the question to ask for anything missing. Then it writes the CRM note, the follow-up email and an import file. |
| **Pipeline** | Shows which open deals need work, why, and what to do first: idle deals, one contact, no economic buyer, close dates that passed or came too soon. |
| **Playbook** | Answers "Can I offer 15% off?" word for word from the approved playbook, or says it doesn't know. Load your own. |
| **AI assistants** | The same engine runs as an [MCP server](#use-it-from-an-ai-assistant) with four read-only tools. |

## Does it work?

Mostly, and here is how often. The engine was frozen before each of these calls was opened, and it ran once.

| Test | Result |
| --- | --- |
| Deal signals on 21 calls it had never seen | **87%** of its quotes were right. It found **75%** of what was there. |
| The first version, on 24 other calls | 69% right, 65% found. It was retrained, frozen again and given the 21 above. |
| Next steps, both sets | 36 right, 2 wrong, 2 missed |
| Signing dates, both sets | 2 right, 1 wrong, 1 missed. Too few to trust yet. |
| Prices, both sets | None invented in 45 calls. None of those calls had an agreed price to find. |
| Playbook answers to 120 new questions | 83 right, 16 wrong, 21 needless "I don't know" |

The calls are realistic but synthetic, and written by another company ([Zime](https://github.com/zime-ai/zime-gtm-skills)). The answer key was written for this project, not by an outside reviewer. Real calls may score lower. [Method, every score and every mistake](docs/evaluation.md).

### What has run for real

This table is built from [recorded checks](reports/live.json). A test against a stand-in does not count.

<!-- live:start -->
| Part | Status | How it was checked |
| --- | --- | --- |
| Reading, approving and exporting a call in the browser | **Works** | Used on the published page in Chrome, 2026-12-31. The same steps run again after every release. |
| Importing a CRM export | **Works** | Loaded files laid out like Salesforce and HubSpot exports on the published page, 2026-12-31. No export from a live account has been tried. |
| The MCP server for AI assistants | **Works** | The official MCP client started the server and read the sample call, 2026-12-31. |
| Claude as a second reader (optional) | Not run yet | Needs an API key. So far only tested against a stand-in for the API. |
| Writing an approved update to Salesforce (optional) | Not run yet | Needs a sandbox login. So far only tested against a stand-in for Salesforce. |
| Posting the pipeline digest to Slack (optional) | Not run yet | Needs a webhook. So far only tested against a stand-in for Slack. |
<!-- live:end -->

## Use it on your own files

Python 3.12 and nothing else.

```sh
git clone https://github.com/iamd4r/gtm-deal-desk && cd gtm-deal-desk
python -m desk call my-call.txt --date 2026-12-18
python -m desk risks --csv my-pipeline.csv
```

`python -m desk --help` lists the rest. Your company may have rules about where transcripts can go, so check them first.

## Use it from an AI assistant

Install the MCP package with `python -m pip install -r requirements-mcp.txt`, then add this to your assistant's MCP settings with your own paths:

```json
{
  "mcpServers": {
    "deal-desk": {
      "command": "/path/to/python",
      "args": ["/path/to/gtm-deal-desk/run_mcp.py"],
      "env": { "DEAL_DESK_CSV": "/path/to/my-pipeline.csv" }
    }
  }
}
```

Then ask it to "review this call" or "which of my deals need work?". The server can read a call, list risky deals, read one deal and look up the playbook. It has no tool that writes. What you ask is shared with the assistant you use.

## How it works

1. **Split the call.** Work out the layout, who is speaking, and which side they are on.
2. **Read it.** Rules find prices, dates and commitments. A small classifier finds the eight deal signals. It returns positions in the text, and quotes are copied from there, so it cannot make one up.
3. **Prove it.** A price or a date has to come from a buyer, in their own words. Everything heard but not proposed is listed with the reason.
4. **You decide.** Accept, edit, skip, or tag a line it missed.

The engine is written twice, in [Python](desk/calls.py) and [JavaScript](web/engine.js), and [a test](tests/parity.test.cjs) checks that both give the same answer on every call and pipeline here. The page is [one file](index.html). [Why it is built this way](docs/design.md).

## Run the tests

```sh
python -m unittest discover
node --test tests/parity.test.cjs
npm install --no-save playwright-core@1.63.0 axe-core@4.14.1 && node --test tests/browser.test.cjs
```

The browser tests drive the real page in Chrome. After each release the same tests run against the [published site](https://github.com/iamd4r/gtm-deal-desk/actions/workflows/live.yml). [Setup](docs/setup.md) covers the optional Claude, Salesforce and Slack connections.

---

Built by **Dar Leslie**. [GitHub](https://github.com/iamd4r) and [LinkedIn](https://www.linkedin.com/in/darleslie). Every company, person and deal in the samples is made up. [Third-party material](THIRD_PARTY.md).
