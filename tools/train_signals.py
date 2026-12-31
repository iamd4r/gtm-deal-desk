"""Train the deal-signal classifier and write data/signal_model.json.

One logistic regression per MEDDICC element. It weighs words, word pairs, the rep's question, the
hand-written rules in data/signals.json and a small table of word meanings, so it can recognise
"nobody told us" even if training only ever said "no one told me".
Needs numpy and scikit-learn; running the app needs neither.

    python tools/train_signals.py            # grouped cross-validation, then train on everything
    python tools/train_signals.py --check    # cross-validation only
    python tools/train_signals.py --vectors wink-embeddings-sg-100d.json   # rebuild the word table

The word table is a compressed slice of wink-embeddings-sg-100d (MIT), which is built from GloVe.
Calls waiting for a blind run are never read here.
"""
import argparse
import base64
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix, hstack
from sklearn.decomposition import PCA
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from desk import DATA  # noqa: E402
from desk import calls  # noqa: E402

KEYS = [s["key"] for s in calls.SIGNALS]
CODES = dict(zip("MERDPICX", ("metrics", "economic_buyer", "decision_criteria", "decision_process",
                              "paper_process", "pain", "champion", "competition")))
STRENGTH, WEIGHT_OWN, SEEN_TWICE, MEANING = 0.5, 0.7, 2, 6
VOCAB, DIMS = 8000, 24


def meaning(s):
    total, norm = calls.meaning(s)
    return [v / norm for v in total] if norm else [0.0] * len(total)


def build_table(path):
    """Keep the common words and every training word, weighted so filler counts for less."""
    vectors = json.loads(Path(path).read_text(encoding="utf8"))["vectors"]
    order = [w for w in vectors if re.fullmatch(r"[a-z]{2,}", w)]
    rank = {w: i for i, w in enumerate(order)}
    text = " ".join(p.read_text(encoding="utf8") for p in [*(DATA / "training").glob("*.txt"), *(DATA / "calls_dev").glob("*"),
                                                           *(DATA / "external/dev").glob("*"), *(DATA / "external/practice").glob("*")])
    extra = sorted({w for w in re.findall(r"[a-z]{2,}", text.lower()) if w in rank and rank[w] >= VOCAB}, key=rank.get)
    words = [w for w in order[:VOCAB] + extra if w not in calls.FILLER]
    grid = np.array([vectors[w][:100] for w in words])
    grid /= np.linalg.norm(grid, axis=1, keepdims=True)
    grid = PCA(DIMS, random_state=0, svd_solver="full").fit_transform(grid - grid.mean(0))
    grid *= np.minimum(1, np.log1p([rank[w] / 20 for w in words]) / np.log1p(3000 / 20))[:, None]
    small = np.clip(np.round(grid / np.abs(grid).max() * 200), -127, 127).astype(np.int8)
    calls.TABLE_FILE.write_text(json.dumps({"source": "wink-embeddings-sg-100d 1.1.0 (MIT), from GloVe", "dims": DIMS,
                                            "words": " ".join(words), "data": base64.b64encode(small.tobytes()).decode()}) + "\n",
                                encoding="utf8")
    print(f"{calls.TABLE_FILE.name}: {len(words)} words, {calls.TABLE_FILE.stat().st_size // 1000} KB")
    calls.TABLE.update(calls.load_table())


def written():
    rows = []
    for path in sorted((DATA / "training").glob("sentences_*.txt")):
        for line in path.read_text(encoding="utf8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            code, text = line.split(" ", 1)
            m = re.match(r"Q: (.*?) >> (.*)", text)
            question, s = (m[1], m[2]) if m else ("", text)
            rows.append({"f": calls.features(calls.tidy(s), True, question), "e": meaning(s), "group": "written", "turn": None,
                         "s": s, "y": {k: int(k in {CODES[c] for c in code if c != "-"}) for k in KEYS}})
    return rows


def drop_rare(rows):
    """A word seen once teaches nothing that will hold up on the next call."""
    count = Counter(f for r in rows for f in r["f"])
    for r in rows:
        r["f"] = {f for f in r["f"] if count[f] >= SEEN_TWICE}


def topic(path, manifest):
    if not path.startswith("external/"):
        return path
    source = manifest["calls"][path.removeprefix("external/")]["path"]
    m = re.match(r"skills/([^/]+)/", source)
    return m[1] if m else re.sub(r"-demo(-call-\d)?\.txt$", "", source.split("/")[-1])


def from_calls():
    manifest = json.loads((DATA / "external/manifest.json").read_text(encoding="utf8"))
    rows = []
    for name in ("calls_dev.json", "calls_practice.json", "calls_blind.json"):
        for path, want in json.loads((DATA / name).read_text(encoding="utf8"))["calls"].items():
            if "blind" in path and not manifest["calls"][path.removeprefix("external/")]["trained_on_after_first_run"]:
                continue
            got = calls.parse((DATA / path).read_text(encoding="utf8"))
            ours = [any(calls.same_person(t["speaker"], x) for x in want["seller"]) for t in got["turns"]]
            for i, t in enumerate(got["turns"]):
                if ours[i]:
                    continue
                question = got["turns"][i - 1]["text"] if i and ours[i - 1] else ""
                for n, (a, b) in enumerate(calls.sentences(t["text"])):
                    s = t["text"][a:b]
                    y = {}
                    for k in KEYS:
                        label = want["signals"][k]
                        y[k] = 1 if i + 1 in label["yes"] else None if i + 1 in label["maybe"] else 0
                    rows.append({"f": calls.features(s, n == 0, question), "e": meaning(s), "group": topic(path, manifest),
                                 "call": path, "turn": i + 1, "s": s, "y": y,
                                 "price": calls.is_price_talk(t["text"], a, b)})
    return rows


def fit(rows, key):
    """A labelled turn can hold several sentences. Keep the one that carries the signal, twice over."""
    keep = {id(r): r["y"][key] for r in rows if r["y"][key] is not None}
    vec = DictVectorizer(sparse=True)
    X = vec.fit_transform([dict.fromkeys(r["f"], 1) for r in rows])
    X = hstack([X, csr_matrix(np.array([r["e"] for r in rows]) * MEANING)]).tocsr()
    model = None
    for _ in range(4):
        if model is not None:
            best = {}
            z = model.decision_function(X)
            for r, v in zip(rows, z):
                if r["turn"] and r["y"][key] == 1:
                    spot = (r["call"], r["turn"])
                    if spot not in best or v > best[spot][0]:
                        best[spot] = (v, id(r))
            chosen = {v[1] for v in best.values()}
            for r in rows:
                if r["turn"] and r["y"][key] == 1:
                    keep[id(r)] = 1 if id(r) in chosen else None
        index = [i for i, r in enumerate(rows) if keep.get(id(r)) is not None]
        y = np.array([keep[id(rows[i])] for i in index])
        w = np.array([1.0 if rows[i]["turn"] else WEIGHT_OWN for i in index])
        w[y == 1] *= min(4.0, (y == 0).sum() / max(1, (y == 1).sum()) / 2)
        model = LogisticRegression(alpha=1 / STRENGTH, max_iter=3000)
        model.fit(X[index], y, sample_weight=w)
    names = vec.get_feature_names_out()
    weights = {n: int(round(1000 * v)) for n, v in zip(names, model.coef_[0]) if round(1000 * v)}
    return {"bias": int(round(1000 * model.intercept_[0])), "weights": weights,
            "meaning": [int(round(1000 * MEANING * v)) for v in model.coef_[0][len(names):]]}


def score(model, row):
    return (model["bias"] + sum(model["weights"].get(f, 0) for f in row["f"])
            + sum(a * b for a, b in zip(model["meaning"], row["e"])))


def grade(picks, rows, key):
    """The same scoring as desk/calls_eval.py: each call's top quote is graded."""
    tp = fp = fn = 0
    for path in sorted({r["call"] for r in rows}):
        mine = [r for r in rows if r["call"] == path]
        yes = {r["turn"] for r in mine if r["y"][key] == 1}
        maybe = {r["turn"] for r in mine if r["y"][key] is None}
        got = picks.get(path)
        if got in yes:
            tp += 1
        elif got in maybe or (got is None and not yes):
            continue
        else:
            fp += got is not None
            fn += bool(yes)
    return tp, fp, fn


def picks_at(scored, key, cut):
    best = {}
    for v, r in scored:
        if key == "metrics" and (not calls.NUMBER.search(r["s"]) or r["price"]):
            continue
        if v >= cut and (r["call"] not in best or v > best[r["call"]][0]):
            best[r["call"]] = (v, r["turn"])
    return {k: t for k, (v, t) in best.items()}


def cross_validate(own, spoken):
    groups = sorted({r["group"] for r in spoken})
    cuts, total = {}, [0, 0, 0]
    for key in KEYS:
        scored = []
        for g in groups:
            model = fit(own + [r for r in spoken if r["group"] != g], key)
            scored += [(score(model, r), r) for r in spoken if r["group"] == g]
        best = None
        for cut in range(-1500, 1600, 100):
            tp, fp, fn = grade(picks_at(scored, key, cut), spoken, key)
            f = 2.5 * tp / (2.5 * tp + 1.5 * fp + fn) if tp else 0  # A wrong quote costs more than a miss.
            if best is None or f > best[0] + 1e-9:
                best = (f, cut, tp, fp, fn)
        f, cut, tp, fp, fn = best
        cuts[key] = cut
        total = [a + b for a, b in zip(total, (tp, fp, fn))]
        print(f"{key:<20} cut {cut:>5}  precision {tp / max(1, tp + fp):.0%}  recall {tp / max(1, tp + fn):.0%}"
              f"  ({tp} right, {fp} wrong, {fn} missed)")
    tp, fp, fn = total
    print(f"{'all eight':<20}            precision {tp / (tp + fp):.0%}  recall {tp / (tp + fn):.0%}")
    return cuts, {"tp": tp, "fp": fp, "fn": fn}


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--check", action="store_true")
    args.add_argument("--vectors", help="path to wink-embeddings-sg-100d.json, only to rebuild the word table")
    args = args.parse_args()
    if args.vectors:
        build_table(args.vectors)
    own, spoken = written(), from_calls()
    drop_rare(own + spoken)
    print(f"{len(own)} written sentences, {len(spoken)} sentences from {len({r['call'] for r in spoken})} calls")
    cuts, cv = cross_validate(own, spoken)
    if args.check:
        return
    fitted = {key: fit(own + spoken, key) for key in KEYS}
    names = sorted({n for m in fitted.values() for n in m["weights"]})
    model = {"version": "signals-v2", "trained_on": {"written": len(own), "from_calls": len(spoken)},
             "cross_validation": cv, "features": names,
             "signals": {k: {"threshold": cuts[k], "bias": m["bias"], "meaning": m["meaning"],
                             "weights": [m["weights"].get(n, 0) for n in names]}
                         for k, m in fitted.items()}}
    out = DATA / "signal_model.json"
    out.write_text(json.dumps(model, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf8")
    print(f"{out.name}: {len(names)} features, {out.stat().st_size // 1000} KB")


if __name__ == "__main__":
    main()
