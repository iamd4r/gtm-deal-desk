"""Build index.html: one offline page holding the engine, the samples and the saved test results.

Every number the page shows comes from a file in reports/ or from running the engine here. The status
table in the README is written from the same recorded checks.
"""
import base64
import hashlib
import json

from desk import DATA, ROOT, TODAY
from desk.calls_eval import evaluate
from desk.pipeline import sample_deals
from desk.playbook import BOOK
from desk.retriever import CONFIG

CALLS = (("bayline", "Sample: a deal that is moving", "D-101"), ("arrowhead", "Sample: a deal that is stuck", "D-104"))
CALL_DATE = "2026-12-18"
WEB = ROOT / "web"


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf8"))


def font(name):
    return "data:font/woff2;base64," + base64.b64encode((WEB / "fonts" / name).read_bytes()).decode()


def proof():
    """The measured results behind the Proof page."""
    keep = ("calls", "speakers_right", "speakers", "fields", "signals", "all_signals")
    blind = {name: {k: read(f"reports/calls-blind-{name}-run.json")[k] for k in keep} for name in ("first", "second")}
    playbook = {engine: {split: {k: read(f"reports/playbook-{engine}-{split}.json")[k]
                                 for k in ("correct", "questions", "false_answers", "unnecessary_abstentions")}
                         for split in ("dev", "heldout")} for engine in ("bm25", "regex")}
    return {"blind": blind, "dev": evaluate("dev")["fields"], "playbook": playbook,
            "live": read("reports/live.json")["checks"], "mcp": read("reports/mcp-session.json")}


def payload():
    calls = [{"id": key, "title": title, "deal": deal, "date": CALL_DATE,
              "text": (DATA / f"samples/{key}.txt").read_text(encoding="utf8").strip()} for key, title, deal in CALLS]
    return {"calls": calls, "deals": sample_deals(), "as_of": TODAY, "signals": read("data/signals.json"),
            "model": read("data/signal_model.json"), "vectors": read("data/word_vectors.json"), "retriever": CONFIG,
            "book": {"edition": BOOK["edition"], "topics": [{k: t[k] for k in ("id", "title", "answer")} for t in BOOK["topics"]]},
            "proof": proof()}


def policy(style, script):
    """Only this exact style and script may run, and nothing on the page may make a request."""
    def digest(text):
        return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf8")).digest()).decode() + "'"
    return (f"default-src 'none'; script-src {digest(script)}; style-src {digest(style)}; font-src data:; img-src data:; "
            "connect-src 'none'; base-uri 'none'; form-action 'none'")


def build():
    source = {name: (WEB / name).read_text(encoding="utf8").strip() for name in ("engine.js", "pipeline.js", "app.js", "style.css", "page.html")}
    style = source["style.css"].replace("/*ARCHIVO*/", font("archivo.woff2")).replace("/*NEWSREADER*/", font("newsreader.woff2"))
    script = "\n".join(source[name] for name in ("engine.js", "pipeline.js", "app.js"))
    if "</script" in script.lower() or "</style" in style.lower():
        raise ValueError("A closing tag inside the script or the style would cut the page short.")
    data = json.dumps(payload(), ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    page = source["page.html"]
    for token, text in (("/*POLICY*/", policy(style, script)), ("/*STYLE*/", style), ("/*LOGIC*/", script), ("/*PAYLOAD*/", data)):
        page = page.replace(token, text)
    return page + "\n"


def readme():
    """The README with its status table filled in from reports/live.json."""
    start, end = "<!-- live:start -->", "<!-- live:end -->"
    text = (ROOT / "README.md").read_text(encoding="utf8")
    before, after = text.split(start)[0], text.split(end)[1]
    rows = [f"| {c['what']} | {'**Works**' if c['ok'] else 'Not run yet'} | {c['how']} |" for c in read("reports/live.json")["checks"]]
    return "\n".join([before + start, "| Part | Status | How it was checked |", "| --- | --- | --- |", *rows, end + after])


if __name__ == "__main__":
    (ROOT / "index.html").write_text(build(), encoding="utf8", newline="\n")
    (ROOT / "README.md").write_text(readme(), encoding="utf8", newline="\n")
