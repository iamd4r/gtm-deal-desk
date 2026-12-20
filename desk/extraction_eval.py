"""Field-level precision and recall for call-review extraction on 12 labelled synthetic calls.

A proposal is a true positive only when its value equals the gold value. A wrong value counts as
one false positive and one false negative. A field whose gold value is null and gets no proposal is
a correct omission and counts in neither precision nor recall.
"""
import json
import os

from . import DATA
from .review import FIELDS, propose

GOLD = DATA / "calls_gold.json"


def same(field, proposed, expected):
    if field == "NextStep":
        norm = lambda s: s.strip().rstrip(".").casefold()
        return norm(proposed) == norm(expected)
    return proposed == expected


def ratio(a, b):
    return a / b if b else None


def evaluate(engine="rules"):
    if engine not in ("rules", "claude"):
        raise ValueError("Choose rules or claude.")
    gold = json.loads(GOLD.read_text(encoding="utf8"))["calls"]
    if len(gold) != 12:
        raise ValueError("Expected 12 labelled calls.")
    counts = {f: {"tp": 0, "fp": 0, "fn": 0, "correct_omissions": 0} for f in FIELDS}
    cases = []
    for name, labels in gold.items():
        text = (DATA / "calls" / name).read_text(encoding="utf8")
        error = None
        try:
            rows = propose(text, engine == "claude")
        except (ValueError, RuntimeError, KeyError) as exc:
            if engine != "claude":
                raise
            rows, error = [], str(exc)
        found = {r["field"]: r["value"] for r in rows}
        fields = {}
        for f in FIELDS:
            want, got = labels[f], found.get(f)
            c = counts[f]
            if got is None and want is None:
                c["correct_omissions"] += 1
                status = "correct omission"
            elif got is None:
                c["fn"] += 1
                status = "missed"
            elif want is None:
                c["fp"] += 1
                status = "should be empty"
            elif same(f, got, want):
                c["tp"] += 1
                status = "correct"
            else:
                c["fp"] += 1
                c["fn"] += 1
                status = "wrong value"
            fields[f] = {"expected": want, "proposed": got, "status": status}
        case = {"call": name, "case": labels["case"], "fields": fields}
        if error:
            case["error"] = error
        cases.append(case)
    total = {k: sum(c[k] for c in counts.values()) for k in ("tp", "fp", "fn", "correct_omissions")}
    per_field = {f: {**c, "precision": ratio(c["tp"], c["tp"] + c["fp"]),
                     "recall": ratio(c["tp"], c["tp"] + c["fn"])} for f, c in counts.items()}
    model = os.getenv("ANTHROPIC_MODEL", "").strip()
    return {"engine": model if engine == "claude" else "Offline rules", "engine_key": engine,
            "calls": len(cases), "gold_values": total["tp"] + total["fn"],
            "proposals": total["tp"] + total["fp"], **total,
            "precision": ratio(total["tp"], total["tp"] + total["fp"]),
            "recall": ratio(total["tp"], total["tp"] + total["fn"]),
            "by_field": per_field, "errors": sum("error" in c for c in cases), "cases": cases}
