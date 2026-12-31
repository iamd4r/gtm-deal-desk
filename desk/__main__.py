"""Run with python -m desk --help from the project root."""
import argparse
import json
import os
import sys
from pathlib import Path

from . import DATA, ROOT
from .brief import amount, as_text
from .calls import review_call
from .integrations import Sandbox, claude_ready, slack
from .pipeline import digest, opportunity, report, report_file
from .playbook import SETS, ask, evaluate, token_rates
from .review import decision, log_review, metrics

SAMPLE, SAMPLE_DATE = DATA / "samples/bayline.txt", "2026-12-18"


def show(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def not_run(what):
    print(f"{what}: not run. ANTHROPIC_API_KEY and ANTHROPIC_MODEL are not both set, so no Claude numbers are reported.")


def read_call(args):
    """Read the transcript with the local engine, or with the API if asked and confirmed."""
    path = args.transcript
    text = sys.stdin.read() if str(path) == "-" else path.read_text(encoding="utf-8-sig")
    day = args.date or (SAMPLE_DATE if path == SAMPLE else None)
    if not args.claude:
        return review_call(text, day)
    if not claude_ready():
        not_run("Claude")
        return None
    if input("Send this transcript to the Claude API? Type SEND: ") != "SEND":
        print("Canceled.")
        return None
    from .llm_reader import read
    return read(text, day)


def call(args):
    found = read_call(args)
    if found:
        show(found) if args.json else print(as_text(found))


def review(args):
    sandbox = Sandbox() if args.salesforce else None
    found = read_call(args)
    if not found:
        return
    current = sandbox.read() if sandbox else opportunity()
    print(sandbox.host if sandbox else "Local practice run on the sample deal. Nothing is written to a CRM.")
    rows = [{"field": f, "value": got["value"], "evidence": got["quote"]}
            for f, got in found["fields"].items() if got and got["value"] != str(current[f])]
    if not rows:
        print("The buyer confirmed nothing that changes this record.")
        return
    choices = {}
    for row in rows:
        key, new = row["field"], row["value"]
        shown = amount(new) if key == "Amount" else new
        print(f"\n\"{row['evidence']}\"\n{key}: {current[key]} -> {shown}")
        pick = input("[a]ccept, [e]dit or Enter to skip: ").strip().lower()
        choices[key] = new if pick == "a" else input("Replacement: ").strip() if pick == "e" else None
    patch, marks = decision(rows, choices)
    print("\nOnly these fields would change")
    show(patch)
    phrase = "APPLY " + sandbox.id if sandbox and patch else "SAVE"
    if input(f"Type {phrase} to go ahead, or press Enter to cancel: ") != phrase:
        print("Canceled. Nothing was saved.")
        return
    if sandbox and patch:
        sandbox.apply(current, patch, phrase)
        print("Salesforce accepted the update.")
    elif not sandbox:
        show({**current, **patch})
    log_review(marks, "claude" if args.claude else "local", "sandbox" if sandbox else "practice")
    show(metrics())


def save(result, name, keep):
    folder = ROOT / ("reports" if keep else ".local")
    folder.mkdir(exist_ok=True)
    file = folder / name
    file.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    return file


def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def run_calls_eval(args):
    from .calls_eval import SETS as CALL_SETS, evaluate as grade, fingerprint, misses, table
    splits = list(CALL_SETS) if args.set == "all" else [args.set]
    reader = review_call
    if args.engine == "claude":
        if not claude_ready():
            not_run("Claude call reading")
            return
        n = sum(len(json.loads((DATA / CALL_SETS[s]).read_text(encoding="utf8"))["calls"]) for s in splits)
        if input(f"This makes {n} paid API calls. Type RUN {n} to begin: ") != f"RUN {n}":
            return
        from .llm_reader import read as reader
    for split in splits:
        result = grade(split, reader)
        result["engine"] = os.environ["ANTHROPIC_MODEL"] if args.engine == "claude" else fingerprint()[:12]
        print(table(result))
        if args.misses:
            print(misses(result))
        print("Full report:", save(result, f"calls-{split}-{args.engine}.json", False).relative_to(ROOT), "\n")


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


def run_risks(args):
    if args.csv:
        data = report_file(args.csv, args.days, args.as_of)
        for note in data["notes"]:
            print(note)
        message = digest(data, args.csv.name)
    else:
        message = digest(report(args.days))
    print(message)
    if args.send and input("Type POST to send this digest to Slack: ") == "POST":
        slack(message)
        print("Slack confirmed delivery.")


def main():
    parser = argparse.ArgumentParser(prog="python -m desk", description="Deal Desk. Reads sales calls and pipelines "
                                     "on your own computer. Uses made-up samples unless you pass a file.")
    cmds = parser.add_subparsers(dest="cmd", required=True)
    for name, text in (("call", "Read a sales call: CRM updates, deal signals and what to ask next"),
                       ("review", "Read a call, then accept, edit or skip each update")):
        p = cmds.add_parser(name, help=text)
        p.add_argument("transcript", nargs="?", type=Path, default=SAMPLE, help="A transcript file, or - for standard input")
        p.add_argument("--date", help="The day of the call, YYYY-MM-DD, so that \"next Friday\" becomes a date")
        p.add_argument("--claude", action="store_true", help="Read it with the Claude API, with every quote checked locally")
        if name == "call":
            p.add_argument("--json", action="store_true", help="Print everything the engine found")
        else:
            p.add_argument("--salesforce", action="store_true", help="Read one sandbox record and ask before writing to it")
    p = cmds.add_parser("risks", help="List the deals that need work")
    p.add_argument("--csv", type=Path, help="A Salesforce or HubSpot export. Leave it out for the sample")
    p.add_argument("--days", type=int, default=14, help="Days without activity before a deal is idle")
    p.add_argument("--as-of", help="Read the export as of this day, YYYY-MM-DD. Today if left out")
    p.add_argument("--send", action="store_true", help="Ask, then post the digest to a Slack webhook")
    p = cmds.add_parser("ask", help="Find an approved playbook answer, or none")
    p.add_argument("question")
    p.add_argument("--engine", choices=["bm25", "regex", "claude"], default="bm25")
    p.add_argument("--claude", action="store_true", help="Same as --engine claude")
    p = cmds.add_parser("calls-eval", help="Score call reading on the labelled calls")
    p.add_argument("--set", choices=["dev", "practice", "blind", "blind2", "all"], default="all")
    p.add_argument("--engine", choices=["local", "claude"], default="local")
    p.add_argument("--misses", action="store_true", help="List every mistake")
    p = cmds.add_parser("eval", help="Score the playbook engines on the dev and held-out questions")
    p.add_argument("--engine", choices=["local", "bm25", "regex", "claude"], default="local",
                   help="local runs bm25 and regex")
    p.add_argument("--set", choices=["dev", "heldout", "both"], default="both")
    p.add_argument("--save", action="store_true", help="Write reports/ instead of .local/")
    p.add_argument("--claude", action="store_true", help="Same as --engine claude")
    p = cmds.add_parser("extract-eval", help="Score the first version's extractor on its 12 calls")
    p.add_argument("--engine", choices=["rules", "claude"], default="rules")
    p.add_argument("--save", action="store_true", help="Write reports/ instead of .local/")
    p.add_argument("--claude", action="store_true", help="Same as --engine claude")
    p = cmds.add_parser("tune", help="Show how the playbook thresholds were chosen")
    p.add_argument("--save", action="store_true", help="Write reports/ instead of .local/")
    cmds.add_parser("metrics", help="How often reviewers accepted, edited or skipped each field")
    cmds.add_parser("mcp", help="Start the read-only MCP server for an AI assistant")
    p = cmds.add_parser("live", help="Test the connections that need your own accounts and record what passed")
    p.add_argument("checks", nargs="*", metavar="check", help="mcp, claude, salesforce or slack. All of them if left out")
    args = parser.parse_args()
    if args.cmd == "review" and args.salesforce and args.transcript == SAMPLE:
        raise ValueError("Pass your own transcript, and check that it belongs to the sandbox opportunity.")
    if args.cmd == "mcp":
        from .mcp_server import server
        server.run(transport="stdio")
    elif args.cmd == "live":
        from .live import CHECKS, run
        if unknown := set(args.checks) - set(CHECKS):
            raise ValueError(f"Unknown check: {', '.join(sorted(unknown))}. Choose from {', '.join(CHECKS)}.")
        sys.exit(0 if run(args.checks) else 1)
    elif args.cmd == "ask":
        engine = "claude" if args.claude else args.engine
        if engine == "claude" and not claude_ready():
            not_run("Claude playbook answer")
            return
        show(ask(args.question, engine))
    elif args.cmd == "metrics":
        show(metrics())
    else:
        {"call": call, "review": review, "risks": run_risks, "calls-eval": run_calls_eval, "eval": run_eval,
         "extract-eval": run_extract_eval, "tune": run_tune}[args.cmd](args)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("Canceled.")
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        sys.exit(str(exc))
