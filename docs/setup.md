# Setup

The app, the command line and the tests work without an account, a key or a package. This page covers the optional connections, the AI assistant, and publishing a change.

## Command line

Use Python 3.12 or newer from the cloned folder. On Windows, `py` works in place of `python`.

| Command | What it does |
| --- | --- |
| `python -m desk call my-call.txt --date 2026-12-18` | Reads a call. The date turns "next Friday" into a day. Use `-` to read from standard input and `--json` for everything it found. |
| `python -m desk review my-call.txt --date 2026-12-18` | Reads a call, then lets you accept, edit or skip each update. Practice only, unless you add `--salesforce`. |
| `python -m desk risks --csv my-pipeline.csv` | Lists the deals that need work. Leave out `--csv` for the sample. |
| `python -m desk ask "Can I offer 15% off?"` | Looks in the sample playbook. |
| `python -m desk calls-eval --misses` | Scores the engine on the labelled calls and lists every mistake. |
| `python -m desk eval` | Scores the playbook answers. |
| `python -m desk live` | Tries each optional connection that has its settings, and records what passed. |

An export needs an account or deal name, a stage, an amount and a close date. In Salesforce, export a report of open opportunities as Details Only, CSV. In HubSpot, export the deals view as CSV. Last activity, next step, owner, contacts and economic buyer are used if they are there.

`review` keeps a log of accept, edit and skip in `.local/`. It holds no names, values or transcript text.

## Optional connections

Put keys in your terminal's environment. Never put them in a file here, in the web page or in a chat. Use test data and a sandbox.

| Service | Settings | What it is allowed to do |
| --- | --- | --- |
| Claude | `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | Read a transcript through the [Messages API](https://platform.claude.com/docs/en/api/messages/create), only when you add `--claude` and type `SEND`. |
| Salesforce | `SF_INSTANCE_URL`, `SF_ACCESS_TOKEN`, `SF_OPPORTUNITY_ID` | Read one opportunity in an [enhanced-domain sandbox](https://help.salesforce.com/s/articleView?id=sf.domain_name_partitioned_domains_sandbox.htm&language=en_US&type=5). Change its amount, close date or next step after you type `APPLY` and its ID. Production addresses are refused. |
| Slack | `SLACK_WEBHOOK_URL` | Post the pipeline digest through an [incoming webhook](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks/) after you type `POST`. |

None of the three has run against the live service yet. To check one:

```sh
python -m desk live claude      # one paid request
python -m desk live salesforce  # reads the record, then asks before writing its own next step back
python -m desk live slack       # asks before posting
python build_demo.py            # puts the result in the app and the README
```

A pass is recorded in [reports/live.json](../reports/live.json) with the date. A failure changes nothing on file.

### Claude as a second reader

```sh
python -m desk call my-call.txt --date 2026-12-18 --claude
python -m desk calls-eval --engine claude --set blind2   # 21 paid requests
```

The first command sends the transcript. The second scores the model on the same locked calls as the local engine. Every answer is checked against the transcript before it is shown. For the playbook, `python -m desk eval --engine claude` also needs `INPUT_PER_MILLION_USD` and `OUTPUT_PER_MILLION_USD` from the [current prices](https://platform.claude.com/docs/en/about-claude/pricing).

### Salesforce

```sh
python -m desk review my-call.txt --date 2026-12-18 --salesforce
```

Check that the call belongs to the opportunity you set. Before it writes, the program reads the record again, stops if anything changed, and sends [If-Unmodified-Since](https://developer.salesforce.com/docs/platform/api-rest/guide/resources-sobject-retrieve-patch.html) with the update. If the connection drops, look at the record before you try again. Tokens are not renewed. Amounts are whole dollars.

## AI assistant

1. Install the package: `python -m pip install -r requirements-mcp.txt`.
2. Add the block from the [README](../README.md#use-it-from-an-ai-assistant) to your assistant's MCP settings, with full paths.
3. Ask: "Use review_call on this transcript. The call was on December 18, 2026."

`DEAL_DESK_CSV` points `list_deal_risks` at your export. Leave it out for the sample. To let the assistant read the sandbox record, also set `ENABLE_SF_READ=1` and the Salesforce settings. It gets the ID, stage, amount and close date, and nothing that writes.

## Change something

```sh
python build_demo.py
python -m unittest discover
node --test tests/parity.test.cjs
npm install --no-save playwright-core@1.63.0 axe-core@4.14.1
node --test tests/browser.test.cjs
```

The browser tests use your installed Chrome. Set `CHROME` to its path if they can't find it, and `PYTHON` for the parity test if Python isn't on your path as `python`. `node tools/record_tour.cjs` records the README tour again and needs ffmpeg.

Two things are locked on purpose. The call engine (`desk/calls.py`, `data/signals.json`, `data/signal_model.json`, `data/word_vectors.json`) carries the hash from its blind test, and a test fails if it changes. The held-out playbook questions carry one too. Changing either means new locked data before any "never seen" number is quoted again.

## Publish

The [site](https://iamd4r.github.io/gtm-deal-desk/) is the `gh-pages` branch: `index.html`, `social.png` and an empty `.nojekyll`. Copy the tested files there. The [live check](https://github.com/iamd4r/gtm-deal-desk/actions/workflows/live.yml) then waits for the new version and runs the browser tests against the published page.
