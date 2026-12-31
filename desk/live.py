"""Run the parts that need a real account, and write down what happened.

`python -m desk live` tries every check whose settings are present and leaves the rest as "not run".
Results go to reports/live.json. The Proof page and the README read their status from that file, so
nothing is marked as working because a test with a stand-in passed.
"""
import asyncio
import importlib.util
import json
import os
import sys
from datetime import date

from . import DATA, ROOT
from .integrations import Sandbox, claude_ready, setting, slack
from .pipeline import digest, report

FILE = ROOT / "reports/live.json"
CALL = DATA / "samples/bayline.txt"
CALL_DATE = "2026-12-18"


def tool_answer(result):
    """The tool's answer as data. The two major versions of the MCP package name the fields differently."""
    if getattr(result, "is_error", False) or getattr(result, "isError", False):
        raise RuntimeError(result.content[0].text)
    data = getattr(result, "structured_content", None) or getattr(result, "structuredContent", None)
    return data or json.loads(result.content[0].text)


async def _mcp_exchange():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-m", "desk", "mcp"], cwd=str(ROOT))
    arguments = {"transcript": CALL.read_text(encoding="utf8"), "call_date": CALL_DATE}
    with open(os.devnull, "w", encoding="utf8") as quiet:
        async with stdio_client(params, errlog=quiet) as (read, write), ClientSession(read, write) as session:
            hello = await session.initialize()
            tools = [t.name for t in (await session.list_tools()).tools]
            answer = tool_answer(await session.call_tool("review_call", arguments))
            about = getattr(hello, "server_info", None) or hello.serverInfo
            return about.name, tools, answer


def one_per_line(answer):
    """The same JSON, with one list item to a line so a person can read it."""
    def item(value):
        return json.dumps(value, ensure_ascii=False)
    parts = [f'  {item(k)}: [\n' + ",\n".join("    " + item(x) for x in v) + "\n  ]" if isinstance(v, list) and v
             else f"  {item(k)}: {item(v)}" for k, v in answer.items()]
    return "{\n" + ",\n".join(parts) + "\n}"


def mcp():
    """The official client starts the server as its own process and reads the sample call."""
    name, tools, answer = asyncio.run(_mcp_exchange())
    values = {u["field"]: u["value"] for u in answer["updates"]}
    if values.get("Amount") != "48000" or values.get("CloseDate") != "2027-01-15":
        raise RuntimeError(f"The server gave the wrong answer: {values}")
    request = {"tool": "review_call", "transcript": "data/samples/bayline.txt", "call_date": CALL_DATE}
    (ROOT / "reports/mcp-session.json").write_text(json.dumps(
        {"server": name, "tools": tools, "request": json.dumps(request),
         "response": one_per_line(answer)}, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    return f"The official MCP client started the server and read the sample call, {date.today()}."


def claude():
    """One paid API call. The model reads the sample call and must land on the same price and signing date."""
    from .llm_reader import read
    got = read(CALL.read_text(encoding="utf8"), CALL_DATE)
    values = {f: v and v["value"] for f, v in got["fields"].items()}
    if values["Amount"] != "48000" or values["CloseDate"] != "2027-01-15":
        raise RuntimeError(f"The API answered, but the checked result was {values}. Dropped: {got['dropped']}")
    return f"{setting('ANTHROPIC_MODEL')} read the sample call through the API, {date.today()}."


def salesforce():
    """Read one sandbox opportunity, then write its own next step back to it if you agree."""
    box = Sandbox()
    record = box.read()
    print(f"Read {record['Name']} ({record['StageName']}).")
    phrase = "APPLY " + box.id
    step = record["NextStep"] or "Deal Desk connection check"
    if input(f"Write the next step \"{step}\" to that record? Type {phrase}: ") != phrase:
        raise RuntimeError("Read one record. The write was not confirmed, so this stays as not run.")
    box.apply(record, {"NextStep": step}, phrase)
    return f"Read and updated one sandbox opportunity, {date.today()}."


def slack_digest():
    """Post the sample digest to the channel behind your webhook."""
    setting("SLACK_WEBHOOK_URL")
    if input("Post the sample digest to Slack? Type POST: ") != "POST":
        raise RuntimeError("Not confirmed, so this stays as not run.")
    slack(digest(report()))
    return f"Posted the sample digest through a webhook, {date.today()}."


CHECKS = {"mcp": mcp, "claude": claude, "salesforce": salesforce, "slack": slack_digest}


def ready(name):
    def has(*names):
        return all(os.getenv(n, "").strip() for n in names)
    return {"mcp": importlib.util.find_spec("mcp") is not None, "claude": claude_ready(),
            "salesforce": has("SF_INSTANCE_URL", "SF_ACCESS_TOKEN", "SF_OPPORTUNITY_ID"),
            "slack": has("SLACK_WEBHOOK_URL")}[name]


def record(name, how):
    """Mark one check as passed. A failure changes nothing on file."""
    saved = json.loads(FILE.read_text(encoding="utf8"))
    row = next(c for c in saved["checks"] if c["id"] == name)
    row.update(ok=True, how=how)
    FILE.write_text(json.dumps(saved, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def run(names=None):
    failed = False
    for name in names or CHECKS:
        if not ready(name):
            print(f"{name:<12}not run. See docs/setup.md for the settings it needs.")
            continue
        try:
            how = CHECKS[name]()
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            failed = True
            print(f"{name:<12}FAILED. {exc}")
            continue
        record(name, how)
        print(f"{name:<12}works. {how}")
    print("Saved in reports/live.json. Run python build_demo.py to update the page.")
    return not failed
