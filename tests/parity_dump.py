"""Everything Python thinks about the calls, questions and pipelines in this repository, as JSON."""
import json
import random
import sys

from desk import DATA
from desk.calls import parse, review_call, sentences
from desk.pipeline import KNOWN, digest, read_csv, report, sample_deals
from desk.playbook import INDEX, load_set


def calls():
    rows, lines = [], []
    for name in ("calls_dev.json", "calls_practice.json", "calls_blind.json", "calls_blind2.json"):
        for path, label in json.loads((DATA / name).read_text(encoding="utf8"))["calls"].items():
            text = (DATA / path).read_text(encoding="utf8")
            lines += [t["text"][a:b] for t in parse(text)["turns"] for a, b in sentences(t["text"])]
            for day in sorted({label["call_date"] or "2027-01-04", "2026-12-29"}):
                for ours in (None, label["seller"]):
                    rows.append({"name": path, "text": text, "date": day, "ours": ours})
    for path in sorted([*(DATA / "calls").glob("*.txt"), *(DATA / "samples").glob("*.txt")]):
        rows.append({"name": path.name, "text": path.read_text(encoding="utf8"), "date": "2026-12-18", "ours": None})
    random.seed(4)  # Shuffled calls find the edges that tidy ones miss.
    for n in range(150):
        names = random.sample(["Ann", "Bob Lee", "Dr. Vu", "Speaker 1", "Rep", "Buyer", "Prospect (Kim, Owner)"], 3)
        text = "\n".join(f"{random.choice(names)}: {' '.join(random.sample(lines, 2))}" for _ in range(9))
        rows.append({"name": f"shuffled {n}", "text": text, "date": "2027-01-31", "ours": None})
    for r in rows:
        r["want"] = review_call(r["text"], r["date"], r["ours"])
    return rows


def pipelines():
    out = []
    for days in (7, 14, 21, 30):
        want = report(days)
        out.append({"name": "sample", "csv": None, "deals": sample_deals(), "as_of": want["as_of"], "days": days,
                    "want": want, "digest": digest(want), "notes": []})
        assert want["deals"] == [{**d, "contact_count": None, "has_buyer": None} for d in want["deals"]]
        for path in sorted((DATA / "samples").glob("*.csv")):
            text = path.read_text(encoding="utf8")
            deals, notes, known = read_csv(text)
            got = report(days, "2026-12-20", deals, known)
            out.append({"name": path.name, "csv": text, "deals": None, "as_of": "2026-12-20", "days": days,
                        "want": got, "digest": digest(got), "notes": notes})
    return out


if __name__ == "__main__":
    assert KNOWN
    questions = [c["question"] for name in ("dev", "heldout") for c in load_set(name)]
    json.dump({"calls": calls(), "questions": [{"question": q, "want": INDEX.select(q)} for q in questions],
               "pipelines": pipelines()}, sys.stdout)
