"""Guard the single-file page: it matches the source, asks for nothing, and may run only its own code."""
import base64
import hashlib
from html.parser import HTMLParser
import json
import re
import unittest

from build_demo import build, readme
from desk import ROOT
from desk.playbook import BOOK
from desk.retriever import CONFIG

PAGE = (ROOT / "index.html").read_text(encoding="utf8")
DATA = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', PAGE, re.S)[1])


class Nodes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.remotes, self.meta = [], [], {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "meta":
            self.meta[attrs.get("name") or attrs.get("property") or attrs.get("http-equiv")] = attrs.get("content")
        if tag == "link" and attrs.get("rel") == "icon" and attrs.get("href", "").startswith("data:"):
            return
        if tag in {"iframe", "link", "img", "object", "embed"} or "src" in attrs:
            self.remotes.append(tag)


def nodes():
    dom = Nodes()
    dom.feed(PAGE)
    return dom


class Page(unittest.TestCase):
    def test_matches_the_source(self):
        self.assertEqual(PAGE, build(), "Run python build_demo.py.")
        dom = nodes()
        self.assertEqual(len(dom.ids), len(set(dom.ids)))
        self.assertEqual(dom.remotes, [])

    def test_only_its_own_code_may_run_and_nothing_may_be_sent(self):
        policy = nodes().meta["Content-Security-Policy"]
        for text in (re.search(r"<style>(.*?)</style>", PAGE, re.S)[1], re.search(r"<script>(.*?)</script>", PAGE, re.S)[1]):
            digest = base64.b64encode(hashlib.sha256(text.encode("utf8")).digest()).decode()
            self.assertIn(f"'sha256-{digest}'", policy)
        self.assertIn("default-src 'none'", policy)
        self.assertIn("connect-src 'none'", policy)
        self.assertNotIn("unsafe", policy)

    def test_code_has_no_way_to_call_out_or_run_text(self):
        code = re.search(r"<script>(.*?)</script>", PAGE, re.S)[1]
        for name in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "EventSource", "importScripts", "eval(",
                     "new Function", "innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
            self.assertNotIn(name, code)
        links = set(re.findall(r"https?://[^\s'\"`)]+", code))
        self.assertEqual(links, {"https://github.com/iamd4r/gtm-deal-desk", "https://www.linkedin.com/in/darleslie",
                                 "http://www.w3.org/2000/svg"})

    def test_page_and_python_share_the_same_data(self):
        for key, path in (("signals", "signals"), ("model", "signal_model"), ("vectors", "word_vectors")):
            self.assertEqual(DATA[key], json.loads((ROOT / f"data/{path}.json").read_text(encoding="utf8")))
        self.assertEqual(DATA["retriever"], CONFIG)
        self.assertEqual([t["answer"] for t in DATA["book"]["topics"]], [t["answer"] for t in BOOK["topics"]])

    def test_status_comes_from_recorded_checks(self):
        live = json.loads((ROOT / "reports/live.json").read_text(encoding="utf8"))["checks"]
        self.assertEqual(DATA["proof"]["live"], live)
        self.assertEqual({c["id"] for c in live}, {"page", "import", "mcp", "claude", "salesforce", "slack"})
        for c in live:
            self.assertRegex(c["how"], r"\d{4}-\d{2}-\d{2}" if c["ok"] else r"^(?:Needs|Not) ")
        self.assertEqual((ROOT / "README.md").read_text(encoding="utf8"), readme(), "Run python build_demo.py.")

    def test_published_numbers_match_the_reports(self):
        second = json.loads((ROOT / "reports/calls-blind-second-run.json").read_text(encoding="utf8"))["all_signals"]
        text = (ROOT / "README.md").read_text(encoding="utf8")
        self.assertIn(f"**{second['precision']:.0%}** of its quotes were right. It found **{second['recall']:.0%}**", text)
        both = [json.loads((ROOT / f"reports/calls-blind-{n}-run.json").read_text(encoding="utf8"))["fields"] for n in ("first", "second")]
        for field, name in (("NextStep", "Next steps"), ("CloseDate", "Signing dates")):
            tp, fp, fn = (sum(b[field][k] for b in both) for k in ("tp", "fp", "fn"))
            self.assertIn(f"| {name}, both sets | {tp} right, {fp} wrong, {fn} missed", text)

    def test_first_playbook_run_is_kept(self):
        first = json.loads((ROOT / "reports/first-run.json").read_text(encoding="utf8"))
        rules = json.loads((ROOT / "reports/first-rules.json").read_text(encoding="utf8"))
        self.assertEqual([t["answer"] for t in rules["topics"]], [t["answer"] for t in BOOK["topics"]])
        for case in first["cases"]:
            matches = [t["id"] for t in rules["topics"]
                       if re.search(t["pattern"], case["question"], re.I | re.ASCII)]
            blocked = re.search(rules["block"], case["question"], re.I | re.ASCII)
            actual = matches[0] if len(matches) == 1 and not blocked else "UNKNOWN"
            self.assertEqual(actual, case["actual"])
