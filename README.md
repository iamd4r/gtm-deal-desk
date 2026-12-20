# GTM Deal Desk

Four tools for the part of selling that starts when a discovery call ends. Follow Bayline Marine, a fictional 240-person manufacturer, from a buyer conversation to a reviewed CRM record. Every account and price here is synthetic.

## Try it in Python 3.12

```sh
python -m desk review
python -m desk ask "Can I give a 15% discount?"
python -m desk eval
python -m desk risks
python -m unittest discover -v
```

The first four commands run locally using the standard library. The review prompt saves only counts and field decisions in an ignored local folder. The optional Claude, Salesforce sandbox and Slack adapters require explicit command-line flags. Install the optional MCP dependency with `python -m pip install -r requirements-mcp.txt` and run `python -m desk mcp` to expose the three read-only tools over stdio.

The [original prospecting demo](https://claude.ai/artifact/9MxbKnYLRvtK2HRPufJMSM) illustrates how Bayline became an opportunity. This repository continues that story with independent sample data.
