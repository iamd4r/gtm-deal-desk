"""Run with python -m desk --help from the project root."""
import argparse
import json
import sys
from pathlib import Path

from . import DATA, ROOT
from .integrations import Sandbox, claude_ready, slack
from .pipeline import digest, opportunity, report
from .playbook import SETS, ask, evaluate, token_rates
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


def save(result, name, keep):
    folder = ROOT / ("reports" if keep else ".local")
    folder.mkdir(exist_ok=True)
    file = folder / name
    file.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    return file


def not_run(what):
    print(f"{what}: not run. ANTHROPIC_API_KEY is not set, so no Claude numbers are reported.")


def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def run_eval(args):
    engine = "claude" if args.claude else args.engine
    splits = ["dev", "heldout"] if args.set == "both" else [args.set]
    engines = ["regex", "bm25"] if engine == "local" else [engine]
    if "claude" in engines:
        if not claude_ready():
            not_run("Claude playbook evaluation")
            return
        token_rates()
        n = sum(SETS[s]["size"] for s in splits)
        if input(f"This uses {n} paid API calls. Type RUN {n} to begin: ") != f"RUN {n}":
            return
    rows = []
    for e in engines:
        for split in splits:
            result = evaluate(e, split)
            file = save(result, f"playbook-{e}-{split}.json", args.save)
            rows.append((result, file))
    print(f"{'Engine':<26}{'Set':<9}{'Correct':>9}{'Acc.':>8}{'False':>7}{'Abstain ok':>12}"
          f"{'Unneeded':>10}{'Median ms':>11}{'p95 ms':>9}")
    for r, _ in rows:
        print(f"{r['engine']:<26}{r['split']:<9}{r['correct']:>5}/{r['questions']:<3}{pct(r['accuracy']):>8}"
              f"{r['false_answers']:>7}{r['correct_abstentions']:>7}/{r['unknown_count']:<4}"
              f"{r['unnecessary_abstentions']:>10}{r['median_ms']:>11.4f}{r['p95_ms']:>9.4f}")
    for r, file in rows:
        print("Full report:", file.relative_to(ROOT))


def run_extract_eval(args):
    from .extraction_eval import evaluate as extraction
    engine = "claude" if args.claude else args.engine
    if engine == "claude":
        if not claude_ready():
            not_run("Claude extraction evaluation")
            return
        if input("This sends 12 synthetic calls to the Claude API. Type RUN 12 to begin: ") != "RUN 12":
            return
    r = extraction(engine)
    file = save(r, f"extraction-{engine}.json", args.save)
    print(f"{r['engine']}: {r['calls']} calls, {r['gold_values']} labelled values, {r['proposals']} proposals")
    print(f"{'Field':<11}{'Precision':>11}{'Recall':>9}{'TP':>5}{'FP':>5}{'FN':>5}")
    for f, c in [*r["by_field"].items(), ("All", r)]:
        print(f"{f:<11}{pct(c['precision']):>11}{pct(c['recall']):>9}{c['tp']:>5}{c['fp']:>5}{c['fn']:>5}")
    for case in r["cases"]:
        for f, v in case["fields"].items():
            if v["status"] not in ("correct", "correct omission"):
                print(f"  {case['call']} {f}: {v['status']} (expected {v['expected']!r}, got {v['proposed']!r})")
    print("Full report:", file.relative_to(ROOT))


def run_tune(args):
    """Reproduce the threshold choice: a grid over both thresholds on the development set only."""
    from .playbook import BOOK, load_set
    from .retriever import CONFIG, Index
    cases = load_set("dev")
    grid = []
    for floor in [x / 10 for x in range(10, 36)]:
        for gap in [x / 100 for x in range(0, 50, 2)]:
            index = Index(BOOK["topics"], {**CONFIG, "min_score": floor, "min_margin": gap})
            picks = [index.select(c["question"])["source"] for c in cases]
            correct = sum(p == c["expected"] for p, c in zip(picks, cases))
            false = sum(p != c["expected"] and p != "UNKNOWN" for p, c in zip(picks, cases))
            grid.append({"min_score": floor, "min_margin": gap, "correct": correct, "false_answers": false})
    best = max((g["correct"], -g["false_answers"]) for g in grid)
    top = [g for g in grid if (g["correct"], -g["false_answers"]) == best]
    print(f"Development set only. Best: {best[0]}/100 correct, {-best[1]} false answers at:")
    for g in top:
        print(f"  min_score {g['min_score']:.1f}  min_margin {g['min_margin']:.2f}")
    print(f"Configured: min_score {CONFIG['min_score']}  min_margin {CONFIG['min_margin']}")
    file = save({"split": "dev", "configured": {k: CONFIG[k] for k in ("min_score", "min_margin")},
                 "best": top, "grid": grid}, "bm25-threshold-grid.json", args.save)
    print("Full grid:", file.relative_to(ROOT))


def main():
    parser = argparse.ArgumentParser(description="Deal Desk | synthetic examples by default")
    cmds = parser.add_subparsers(dest="cmd", required=True)
    p = cmds.add_parser("review", help="Propose changes and review them with a rep")
    p.add_argument("--transcript", type=Path, default=DATA / "sample_call.txt")
    p.add_argument("--claude", action="store_true")
    p.add_argument("--salesforce", action="store_true", help="Read one sandbox record, ask before PATCH")
    p = cmds.add_parser("ask", help="Find a supported answer or abstain")
    p.add_argument("question")
    p.add_argument("--engine", choices=["bm25", "regex", "claude"], default="bm25")
    p.add_argument("--claude", action="store_true", help="Same as --engine claude")
    p = cmds.add_parser("eval", help="Score the playbook engines on the dev and held-out sets")
    p.add_argument("--engine", choices=["local", "bm25", "regex", "claude"], default="local",
                   help="local runs bm25 and regex")
    p.add_argument("--set", choices=["dev", "heldout", "both"], default="both")
    p.add_argument("--save", action="store_true", help="Write reports/ instead of .local/")
    p.add_argument("--claude", action="store_true", help="Same as --engine claude")
    p = cmds.add_parser("extract-eval", help="Precision and recall on 12 labelled synthetic calls")
    p.add_argument("--engine", choices=["rules", "claude"], default="rules")
    p.add_argument("--save", action="store_true", help="Write reports/ instead of .local/")
    p.add_argument("--claude", action="store_true", help="Same as --engine claude")
    p = cmds.add_parser("tune", help="Show the BM25 threshold grid on the development set")
    p.add_argument("--save", action="store_true", help="Write reports/ instead of .local/")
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
        engine = "claude" if args.claude else args.engine
        if engine == "claude" and not claude_ready():
            not_run("Claude playbook answer")
            return
        show(ask(args.question, engine))
    elif args.cmd == "risks":
        message = digest(report(args.days))
        print(message)
        if args.send and input("Type POST to send the sample digest to Slack: ") == "POST":
            slack(message)
            print("Slack confirmed delivery.")
    elif args.cmd == "eval":
        run_eval(args)
    elif args.cmd == "extract-eval":
        run_extract_eval(args)
    elif args.cmd == "tune":
        run_tune(args)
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
