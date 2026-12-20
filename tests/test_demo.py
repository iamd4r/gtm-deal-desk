"""Guard the single-file distribution and its data inputs."""
from html.parser import HTMLParser
import json
import re
import unittest

from build_demo import build
from desk import ROOT
from desk.playbook import BOOK


class Nodes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.remotes = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "link" and attrs.get("rel") == "icon" and attrs.get("href", "").startswith("data:image/svg+xml,"):
            return
        if tag in {"iframe", "link", "img"} or "src" in attrs:
            self.remotes.append(tag)


class Demo(unittest.TestCase):
    def test_rebuild_and_identifiers(self):
        s = build()
        self.assertEqual((ROOT / "index.html").read_text(encoding="utf8"), s)
        dom = Nodes()
        dom.feed(s)
        self.assertEqual(len(dom.ids), len(set(dom.ids)))
        self.assertFalse(set(re.findall(r"\$\('([a-zA-Z]+)'\)", s)) - set(dom.ids))
        self.assertEqual(dom.remotes, [])

    def test_navigation_is_self_contained(self):
        page = build()
        links = re.findall(r'<a [^>]*href="([^"]+)"', page)
        self.assertEqual([u for u in links if not u.startswith("#")],
                         ["https://github.com/iamd4r/gtm-deal-desk"])
        self.assertIn('data-page="prospecting"', page)
        self.assertNotRegex(page, r"(?i)\b(?:fetch|XMLHttpRequest|WebSocket)\(")

    def test_preserve_first_run(self):
        first = json.loads((ROOT / "reports/first-run.json").read_text(encoding="utf8"))
        rules = json.loads((ROOT / "reports/first-rules.json").read_text(encoding="utf8"))
        self.assertEqual([t["answer"] for t in rules["topics"]], [t["answer"] for t in BOOK["topics"]])
        for case in first["cases"]:
            matches = [t["id"] for t in rules["topics"]
                       if re.search(t["pattern"], case["question"], re.I | re.ASCII)]
            blocked = re.search(rules["block"], case["question"], re.I | re.ASCII)
            actual = matches[0] if len(matches) == 1 and not blocked else "UNKNOWN"
            self.assertEqual(actual, case["actual"])
