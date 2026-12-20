"""Bundle a zero-install walkthrough from local SQL results and the saved evaluation reports."""
import json

from desk import DATA, ROOT
from desk.pipeline import report, opportunity, digest
from desk.review import propose
from desk.playbook import ABSTAIN, BOOK, ENGINES, ask
from desk.retriever import CONFIG

SUMMARY = ("engine", "split", "questions", "answered", "correct", "accuracy", "unknown_count",
           "correct_abstentions", "false_answers", "unnecessary_abstentions", "unsupported_text",
           "median_ms", "p95_ms", "by_section")


def playbook_reports():
    out = {}
    for engine in [e for e in ENGINES if e != "claude"]:
        for split in ("dev", "heldout"):
            saved = json.loads((ROOT / f"reports/playbook-{engine}-{split}.json").read_text(encoding="utf8"))
            if any(ask(c["question"], engine)["source"] != c["actual"] for c in saved["cases"]):
                raise ValueError("Refresh the saved evaluation reports (python -m desk eval --save).")
            out.setdefault(engine, {})[split] = {
                **{k: saved[k] for k in SUMMARY},
                "cases": [{"q": c["question"], "e": c["expected"], "a": c["actual"],
                           "cat": c.get("category", "")} for c in saved["cases"]]}
    return out


def extraction_reports():
    keep = ("calls", "gold_values", "proposals", "tp", "fp", "fn", "precision", "recall")
    return {name: {k: json.loads((ROOT / f"reports/{name}.json").read_text(encoding="utf8"))[k] for k in keep}
            for name in ("extraction-rules-before-fix", "extraction-rules")}


def build():
    calls = []
    for filename in ("sample_call.txt", "uncertain_call.txt"):
        script = (DATA / filename).read_text(encoding="utf8")
        calls.append({"lines": script.splitlines(), "proposals": propose(script)})
    snapshots = {n: report(n) for n in [7, 14, 21, 30]}
    for n, data in snapshots.items():
        data["digest"] = digest(data)
    payload = {"calls": calls, "opportunity": opportunity(), "snapshots": snapshots,
               "reports": playbook_reports(), "extraction": extraction_reports(),
               "book": BOOK, "retriever": CONFIG, "unknown": ABSTAIN}
    template = (ROOT / "web/page.html").read_text(encoding="utf8")
    for token, source in [("/*STYLE*/", "style.css"), ("/*LOGIC*/", "app.js")]:
        template = template.replace(token, (ROOT / "web" / source).read_text(encoding="utf8"))
    return template.replace("/*PAYLOAD*/", json.dumps(payload, ensure_ascii=False,
                                                      separators=(",", ":")).replace("<", r"\u003c"))


if __name__ == "__main__":
    (ROOT / "index.html").write_text(build(), encoding="utf8")
