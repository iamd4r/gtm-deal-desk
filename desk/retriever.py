"""BM25 passage retrieval with an abstention rule. web/app.js mirrors this file step for step.

The synonyms, stopwords, BM25 constants and the two thresholds live in data/retriever.json, so the
Python engine and the browser demo read the same values. They were tuned on the 100-question
development set only (docs/evaluation.md).
"""
import json
import math
import re

from . import DATA

CONFIG = json.loads((DATA / "retriever.json").read_text(encoding="utf8"))
UNKNOWN = "UNKNOWN"
_WORD = re.compile(r"[a-z0-9]+")


def stem(word):
    """A deliberately small suffix stripper. Synonyms repair the few collisions it causes."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 5 and word.endswith("ing"):
        return word[:-3]
    if len(word) > 4 and word.endswith("ed"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def terms(text, config=CONFIG):
    """Lowercase, rewrite phrases, split, map synonyms, stem, drop stopwords."""
    text = " " + " ".join(_WORD.findall(text.lower())) + " "
    for phrase, replacement in config["phrases"]:
        text = text.replace(" " + phrase + " ", " " + replacement + " ")
    synonyms, stop = config["synonyms"], set(config["stopwords"])
    out = []
    for word in text.split():
        mapped = synonyms.get(word)
        if mapped is None:
            root = stem(word)
            mapped = synonyms.get(root, root)
        out.extend(t for t in mapped.split() if t not in stop)
    return out


class Index:
    """Okapi BM25 over each passage's title (repeated title_weight times) and answer text."""

    def __init__(self, topics, config=CONFIG):
        self.config = config
        self.guard = re.compile(config["guard"], re.I | re.ASCII)
        self.ids = [t["id"] for t in topics]
        weight = config["title_weight"]
        self.docs = [terms(t["title"], config) * weight + terms(t["answer"], config) for t in topics]
        self.avg = sum(len(d) for d in self.docs) / len(self.docs)
        n = len(self.docs)
        df = {}
        for doc in self.docs:
            for term in set(doc):
                df[term] = df.get(term, 0) + 1
        self.idf = {t: math.log(1 + (n - k + 0.5) / (k + 0.5)) for t, k in df.items()}
        self.tf = []
        for doc in self.docs:
            counts = {}
            for term in doc:
                counts[term] = counts.get(term, 0) + 1
            self.tf.append(counts)

    def scores(self, query_terms):
        k1, b = self.config["k1"], self.config["b"]
        unique = list(dict.fromkeys(query_terms))
        result = []
        for doc, counts in zip(self.docs, self.tf):
            norm = k1 * (1 - b + b * len(doc) / self.avg)
            score = 0.0
            for t in unique:
                f = counts.get(t, 0)
                if f:
                    score += self.idf[t] * f * (k1 + 1) / (f + norm)
            result.append(score)
        return result

    def select(self, question):
        """Return the chosen passage ID (or UNKNOWN), its score, the margin and the reason."""
        if self.guard.search(question):
            return {"source": UNKNOWN, "score": 0.0, "margin": 0.0, "runner_up": None,
                    "reason": "guard",
                    "explain": "Asks for an action, a document or private data, not a policy answer."}
        scores = self.scores(terms(question, self.config))
        order = sorted(range(len(scores)), key=lambda i: (-scores[i], i))
        top, second = scores[order[0]], scores[order[1]]
        margin = (top - second) / top if top > 0 else 0.0
        info = {"score": round(top, 4), "margin": round(margin, 4), "runner_up": self.ids[order[1]]}
        floor, gap = self.config["min_score"], self.config["min_margin"]
        if top < floor:
            return {"source": UNKNOWN, **info, "reason": "low_score",
                    "explain": f"Best match scores {top:.2f}, below the {floor} threshold."}
        if margin < gap:
            return {"source": UNKNOWN, **info, "reason": "ambiguous",
                    "explain": f"{self.ids[order[0]]} and {self.ids[order[1]]} score within "
                               f"{round(margin * 100)}% of each other (minimum gap {round(gap * 100)}%)."}
        return {"source": self.ids[order[0]], **info, "reason": "answered",
                "explain": f"{self.ids[order[0]]} scores {top:.2f}, {round(margin * 100)}% ahead of "
                           f"{self.ids[order[1]]}."}
