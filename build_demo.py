"""Bundle a zero-install walkthrough from local SQL results and the saved playbook audit."""
import json
from pathlib import Path

from desk import DATA, ROOT
from desk.pipeline import report, opportunity, digest
from desk.review import propose
from desk.playbook import BOOK, ABSTAIN, local_select


def build():
    calls = []
    for filename in ("sample_call.txt", "uncertain_call.txt"):
        script = (DATA / filename).read_text(encoding="utf8")
        calls.append({"lines": script.splitlines(), "proposals": propose(script)})
    audit = json.loads((ROOT / "reports/local.json").read_text(encoding="utf8"))
    if any(local_select(c["question"]) != c["actual"] for c in audit["cases"]):
        raise ValueError("Refresh the local evaluation report before rebuilding.")
    snapshots = {n: report(n) for n in [7, 14, 21, 30]}
    for n, data in snapshots.items():
        data["digest"] = digest(data)
    payload = {"calls": calls, "opportunity": opportunity(), "snapshots": snapshots,
               "audit": audit, "book": BOOK, "unknown": ABSTAIN}
    template = (ROOT / "web/page.html").read_text(encoding="utf8")
    for token, source in [("/*STYLE*/", "style.css"), ("/*LOGIC*/", "app.js")]:
        template = template.replace(token, (ROOT / "web" / source).read_text(encoding="utf8"))
    return template.replace("/*PAYLOAD*/", json.dumps(payload, ensure_ascii=False,
                                                      separators=(",", ":")).replace("<", r"\u003c"))


if __name__ == "__main__":
    (ROOT / "index.html").write_text(build(), encoding="utf8")
