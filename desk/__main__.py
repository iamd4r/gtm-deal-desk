"""Run with python -m desk --help from the project root."""
import argparse
import json
import sys
from pathlib import Path

from . import DATA, ROOT
from .integrations import Sandbox, slack
from .pipeline import digest, opportunity, report
from .playbook import ask, evaluate, token_rates
from .review import decision, log_review, metrics, propose


def show(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def review(args):
    sandbox = Sandbox() if args.salesforce else None
    current = sandbox.read() if sandbox else opportunity()
    print(sandbox.host if sandbox else "Local sandbox. No Salesforce write.")
    show(current)
    text = args.transcript.read_text(encoding="utf8")
    if args.claude and input("Send this transcript to the Claude API? Type SEND: ") != "SEND":
        print("Canceled.")
        return
    rows = propose(text, args.claude)
    if not rows:
        print("No supported changes. Review the call manually.")
        return
    choices = {}
    for row in rows:
        key, new = row["field"], row["value"]
        print(f"\n{row['evidence']}\n{key} | {current[key]} -> {new}")
        pick = input("[a]ccept / [e]dit / [Enter] skip: ").strip().lower()
        choices[key] = new if pick == "a" else input("Replacement: ").strip() if pick == "e" else None
    patch, marks = decision(rows, choices)
    print("\nReview decisions")
    show(marks)
    print("Only these fields would change")
    show(patch)
    phrase = "APPLY " + sandbox.id if sandbox and patch else "SAVE"
    action = "write this sandbox record" if sandbox and patch else "record this local review"
    confirm = input(f"Type {phrase} to {action}, or press Enter to cancel: ")
    if confirm != phrase:
        print("Canceled. No changes saved.")
        return
    if sandbox and patch:
        sandbox.apply(current, patch, confirm)
        print("Sandbox PATCH accepted.")
    elif not sandbox:
        print("Local record preview. The seed data is unchanged.")
        show({**current, **patch})
    log_review(marks, "claude" if args.claude else "rules", "sandbox" if sandbox else "local")
    show(metrics())


def main():
    parser = argparse.ArgumentParser(description="Deal Desk | synthetic examples by default")
    cmds = parser.add_subparsers(dest="cmd", required=True)
    p = cmds.add_parser("review", help="Propose changes and review them with a rep")
    p.add_argument("--transcript", type=Path, default=DATA / "sample_call.txt")
    p.add_argument("--claude", action="store_true")
    p.add_argument("--salesforce", action="store_true", help="Read one sandbox record, ask before PATCH")
    p = cmds.add_parser("ask", help="Find a supported answer or abstain")
    p.add_argument("question")
    p.add_argument("--claude", action="store_true")
    p = cmds.add_parser("eval", help="Score all 100 playbook questions")
    p.add_argument("--claude", action="store_true")
    p = cmds.add_parser("risks", help="Run SQL and print a Slack digest")
    p.add_argument("--days", type=int, default=14)
    p.add_argument("--send", action="store_true", help="Prompt before posting through a webhook")
    cmds.add_parser("metrics", help="Local field agreement by provider and field")
    cmds.add_parser("mcp", help="Start a read-only stdio MCP server")
    args = parser.parse_args()
    if args.cmd == "review":
        if args.salesforce and args.transcript == DATA / "sample_call.txt":
            raise ValueError("Pass --transcript explicitly and verify it belongs to the test opportunity.")
        review(args)
    elif args.cmd == "metrics":
        show(metrics())
    elif args.cmd == "ask":
        show(ask(args.question, args.claude))
    elif args.cmd == "risks":
        message = digest(report(args.days))
        print(message)
        if args.send and input("Type POST to send the sample digest to Slack: ") == "POST":
            slack(message)
            print("Slack confirmed delivery.")
    elif args.cmd == "eval":
        if args.claude:
            token_rates()
            if input("This uses 100 paid API calls. Type RUN 100 to begin: ") != "RUN 100":
                return
        result = evaluate(args.claude)
        folder = ROOT / ".local"
        folder.mkdir(exist_ok=True)
        file = folder / ("claude.json" if args.claude else "rules.json")
        file.write_text(json.dumps(result, indent=2), encoding="utf8")
        show({k: v for k, v in result.items() if k != "cases"})
        print("Full report:", file)
    else:
        from .mcp_server import server
        server.run(transport="stdio")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("Canceled.")
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        sys.exit(str(exc))
