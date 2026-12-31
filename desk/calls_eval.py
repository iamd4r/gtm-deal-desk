"""Grade the call engine against a labelled set. docs/labelling-guide.md has the rules.

The engine's first quote for each signal is graded. `maybe` turns are left out of the score.
"""
import hashlib
import json

from . import DATA, ROOT
from .calls import SIGNALS, review_call

SETS = {"dev": "calls_dev.json", "practice": "calls_practice.json", "blind": "calls_blind.json", "blind2": "calls_blind2.json"}
KEYS = [s["key"] for s in SIGNALS]


def fingerprint():
    """One hash over everything that decides what the engine reads."""
    h = hashlib.sha256()
    for path in ("desk/calls.py", "data/signals.json", "data/signal_model.json", "data/word_vectors.json"):
        h.update((ROOT / path).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def ratio(a, b):
    return a / b if b else None


def tally():
    return {"tp": 0, "fp": 0, "fn": 0, "skipped": 0}


def grade_value(count, got, want):
    if got is None and want is None:
        return "correct, nothing to find"
    if got == want:
        count["tp"] += 1
        return "correct"
    count["fp"] += got is not None
    count["fn"] += want is not None
    return "missed" if got is None else "should be empty" if want is None else "wrong value"


def grade_turn(count, got, yes, maybe):
    if got in yes:
        count["tp"] += 1
        return "correct"
    if got in maybe or (got is None and not yes and maybe):
        count["skipped"] += 1
        return "arguable"
    if got is None and not yes:
        return "correct, nothing to find"
    count["fp"] += got is not None
    count["fn"] += bool(yes)
    return "missed" if got is None else "should be empty" if not yes else "wrong quote"


def finish(count):
    return {**count, "precision": ratio(count["tp"], count["tp"] + count["fp"]),
            "recall": ratio(count["tp"], count["tp"] + count["fn"])}


def evaluate(split="dev", review=review_call):
    gold = json.loads((DATA / SETS[split]).read_text(encoding="utf8"))["calls"]
    names = ["Amount", "CloseDate", "NextStep", *KEYS]
    counts = {n: tally() for n in names}
    sides = [0, 0]
    cases = []
    for path, want in gold.items():
        text = (DATA / path).read_text(encoding="utf8")
        guess = review_call(text, want["call_date"])  # Who is selling is always worked out locally.
        sellers = {s["name"] for s in guess["speakers"] if s["ours"]}
        right = [(s["name"] in sellers) == any(s["name"].split()[0] == x.split()[0] for x in want["seller"])
                 for s in guess["speakers"]]
        sides[0] += sum(right)
        sides[1] += len(right)
        got = review(text, want["call_date"], want["seller"])  # Grade the reading, not the side guess.
        fields = got["fields"]
        amount = int(fields["Amount"]["value"]) if fields["Amount"] else None
        close = fields["CloseDate"]["value"] if fields["CloseDate"] else None
        step = fields["NextStep"]["turn"] if fields["NextStep"] else None
        row = {"call": path, "sides_right": all(right),
               "Amount": [grade_value(counts["Amount"], amount, want["Amount"]), amount, want["Amount"]],
               "CloseDate": [grade_value(counts["CloseDate"], close, want["CloseDate"]), close, want["CloseDate"]],
               "NextStep": [grade_turn(counts["NextStep"], step, want["NextStep"], []), step, want["NextStep"]]}
        for key in KEYS:
            quotes = got["signals"][key]["evidence"]
            pick = quotes[0]["turn"] if quotes else None
            label = want["signals"][key]
            row[key] = [grade_turn(counts[key], pick, label["yes"], label["maybe"]), pick, label["yes"]]
        cases.append(row)
    fields = {n: finish(counts[n]) for n in names[:3]}
    signals = {n: finish(counts[n]) for n in KEYS}
    total = finish({k: sum(counts[n][k] for n in KEYS) for k in tally()})
    return {"split": split, "calls": len(cases), "speakers_right": sides[0], "speakers": sides[1],
            "fields": fields, "signals": signals, "all_signals": total, "cases": cases}


def pct(x):
    return "n/a" if x is None else f"{100 * x:.0f}%"


def table(r):
    lines = [f"{r['calls']} calls ({r['split']}). Speakers on the right side: {r['speakers_right']}/{r['speakers']}",
             f"{'':<20}{'Precision':>10}{'Recall':>8}{'TP':>5}{'FP':>5}{'FN':>5}{'Arguable':>10}"]
    for name, c in [*r["fields"].items(), *r["signals"].items(), ("All eight signals", r["all_signals"])]:
        lines.append(f"{name:<20}{pct(c['precision']):>10}{pct(c['recall']):>8}{c['tp']:>5}{c['fp']:>5}"
                     f"{c['fn']:>5}{c['skipped']:>10}")
    return "\n".join(lines)


def misses(r):
    out = []
    for case in r["cases"]:
        for name in ["Amount", "CloseDate", "NextStep", *KEYS]:
            status, got, want = case[name]
            if status not in ("correct", "correct, nothing to find", "arguable"):
                out.append(f"  {case['call']:<24}{name:<20}{status:<18}got {got}, expected {want or 'nothing'}")
    return "\n".join(out)
