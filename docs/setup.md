# Running Deal Desk

Use Python 3.12 from the cloned folder. Windows users can substitute `py -3.12` for `python`. Open [the offline demo](../index.html) locally for a tour without credentials.

## Start with a local call

```sh
python -m desk review
python -m desk review --transcript data/uncertain_call.txt
python -m desk metrics
```

Enter `a` to accept a proposal, `e` to edit it or Enter to skip it. Check the final diff and type `SAVE` to record a local review. The sample opportunity resets each run. The local JSONL log contains timestamps, provider, destination and field-level decisions. The program excludes transcripts and proposed values from the log. Remove your local log to reset metrics.

For your own **synthetic** transcript, keep it in the ignored `.private/` directory. Use one speaker per line with exact `Buyer:` or `Rep:` prefixes. The rule-based extractor recognizes the explicit phrases shown in [the sample](../data/sample_call.txt). The Claude adapter can handle more wording, subject to the same quote and value checks. It may still miss negations or corrections across lines. A person must resolve ambiguity.

## Optional connections

Set secrets in the terminal environment or a secret manager. This program does not read an env file. Do not paste secrets into the demo, GitHub, screenshots or configuration committed to the repository. Use only synthetic data and a dedicated sandbox. Live services remain unverified here.

| Service | Variables | Behavior |
| --- | --- | --- |
| Claude | `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, and for evaluation `INPUT_PER_MILLION_USD` and `OUTPUT_PER_MILLION_USD` | Only an explicit Claude flag or `--engine claude` invokes the [Messages API](https://platform.claude.com/docs/en/api/messages/create). The request offers one tool and forces it; a reply without exactly one tool call is rejected. Without a key and a model, every Claude command prints “not run”. |
| Salesforce | `SF_INSTANCE_URL`, `SF_ACCESS_TOKEN`, `SF_OPPORTUNITY_ID` | Use a short-lived token limited to the test record, an [enhanced sandbox domain](https://help.salesforce.com/s/articleView?id=sf.domain_name_partitioned_domains_sandbox.htm&language=en_US&type=5), and a 15- or 18-character opportunity ID starting with 006. |
| Slack | `SLACK_WEBHOOK_URL` | Use an [incoming webhook](https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks/) bound to a test channel. The message is a synthetic SQL digest. |

### Claude and Salesforce review

```sh
python -m desk review --claude
python -m desk review --transcript .private/example.txt --salesforce
python -m desk review --transcript .private/example.txt --claude --salesforce
```

The Claude path asks for `SEND` before sharing the transcript. It sends the transcript and extraction instructions, without the Salesforce token or current record. Salesforce mode reads exactly the configured test opportunity and displays it. Verify the record matches the transcript. After field review, type `APPLY` followed by a space and the displayed configured ID to write. Empty confirmation cancels. No stage, owner, contacts or free-form field names can be written. Configure the sandbox in USD for the whole-dollar example.

The adapter uses REST v62.0, compares a fresh snapshot and sets [If-Unmodified-Since](https://developer.salesforce.com/docs/platform/api-rest/guide/resources-sobject-retrieve-patch.html) on PATCH. This reduces accidental overwrites. It does not provide a transaction across services. If a connection drops, inspect the record before trying again. A conflict requires a new review. This prototype has no OAuth renewal or background retry.

### Playbook, extraction and cost

```sh
python -m desk ask "Can I offer a discount?" --engine claude
python -m desk eval --engine claude --set heldout
python -m desk extract-eval --engine claude
```

The first command makes one paid request. The evaluations ask for confirmation before 100, 120 or 220 playbook requests, or 12 extraction requests. Cost uses `INPUT_PER_MILLION_USD` and `OUTPUT_PER_MILLION_USD` from the [current rate sheet](https://platform.claude.com/docs/en/about-claude/pricing); for the default model they fall back to $4 and $20 if unset. The estimator uses standard uncached input and output tokens, rejects cache-priced usage and excludes discounts, infrastructure and taxes. During an evaluation a failed request counts as an abstention and is listed under `errors`; requests already completed may still cost money. Reports go to `.local/` unless you pass `--save`.

The local engines need no key: `python -m desk eval --engine bm25 --set heldout`, or `--engine regex` for the v1 baseline. `python -m desk tune` prints the development-set grid behind the two BM25 thresholds.

### Slack

```sh
python -m desk risks --days 21
python -m desk risks --days 21 --send
```

The second command prints the exact text and asks for `POST`. The default command only prints it. The fixture date is fixed at December 20, 2026 for repeatable demos.

## Connect a local MCP client

1. Create a virtual environment and install `requirements-mcp.txt` into that environment.
2. Run `python -m unittest tests.test_mcp -v`. It starts a subprocess, connects with the [official SDK](https://github.com/modelcontextprotocol/python-sdk), lists the three tools and calls each one.
3. For a client supporting local stdio servers, merge this example into its existing MCP configuration. Replace both paths with absolute paths. The launcher works from any working directory.

```json
{
  "mcpServers": {
    "deal-desk": {
      "command": "C:/Projects/gtm-deal-desk/.venv/Scripts/python.exe",
      "args": ["C:/Projects/gtm-deal-desk/run_mcp.py"]
    }
  }
}
```

No token is needed for local examples. Ask the client “Use get_opportunity for D-101. Then use list_deal_risks at 14 days. Why does this deal still need attention?” The expected distinction is between an agreed price and a confirmed economic buyer.

To read one real sandbox record, explicitly pass `ENABLE_SF_READ=1` and the three Salesforce variables into the server process via a secure local environment. Use `get_opportunity` with `deal_id` set to `sandbox`. The client receives only ID, stage, amount and close date. This sends those values into the MCP client context. The other tools remain local. The server exposes no write operations.

## Rebuild and test

```sh
python build_demo.py
python -m unittest discover -v
node --check web/app.js
npm install --ignore-scripts --no-save --package-lock=false jsdom@26.1.0
node --test tests/ui.test.cjs
```

Node and jsdom are for development tests only. The CI workflow checks that the committed page matches the sources. If you deliberately revise the playbook or `data/retriever.json`, tune on the development set only, run `python -m desk eval`, inspect the per-case output in `.local/`, save the reviewed run with `python -m desk eval --save` and then rebuild. The held-out set has already been used once; a change made after reading its results needs a new blind set before any held-out number is quoted again. Never commit private logs.

### GitHub Pages

The [public demo](https://iamd4r.github.io/gtm-deal-desk/) serves the root of the `gh-pages` branch. Only `index.html` and the empty `.nojekyll` marker are published there. After a browser change, rebuild on `main`, run the checks above and commit the new bundle. Update `index.html` on `gh-pages` with that tested copy. Check the Pages deployment in Actions, then open the public link in a fresh browser window.
