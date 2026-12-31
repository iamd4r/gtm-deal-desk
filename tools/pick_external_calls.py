"""Pick outside sales calls by hash, so nobody chooses the easy ones.

Source: https://github.com/zime-ai/zime-gtm-skills (MIT, synthetic B2B calls written by Zime).
The rule was fixed before any call was opened:
  1. Take every sample call in the repository.
  2. Drop calls that are not a seller talking to a buyer (channel partners, coaching, digests).
  3. Sort by the SHA-256 of the file's path. The first 8 are for development, the next 24 are blind.

Usage: python tools/pick_external_calls.py PATH_TO_CLONE
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POOL = re.compile(r"^(skills/[^/]+/assets/sample-(transcript|call)[^/]*|evals/illustrative/transcripts/[^/]+)\.txt$")
SKIP = re.compile(r"partner|registration|ramp-status|coaching|digest")
DEV, BLIND = 8, 24


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, check=True).stdout


def main(repo):
    paths = git(repo, "ls-tree", "-r", "--name-only", "HEAD").decode().splitlines()
    pool = sorted((p for p in paths if POOL.match(p) and not SKIP.search(p)),
                  key=lambda p: hashlib.sha256(p.encode()).hexdigest())
    out = {"source": "https://github.com/zime-ai/zime-gtm-skills", "licence": "MIT, copyright (c) 2026 Zime",
           "commit": git(repo, "rev-parse", "HEAD").decode().strip(), "pool": len(pool),
           "rule": "sorted by SHA-256 of path; first 8 dev, next 24 blind", "calls": {}}
    for i, path in enumerate(pool[:DEV + BLIND]):
        split, n = ("dev", i + 1) if i < DEV else ("blind", i - DEV + 1)
        name = f"{split}/{'d' if split == 'dev' else 'z'}{n:02d}.txt"
        body = git(repo, "show", f"HEAD:{path}")
        target = ROOT / "data/external" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        out["calls"][name] = {"path": path, "sha256": hashlib.sha256(body).hexdigest()}
    (ROOT / "data/external/manifest.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf8")
    (ROOT / "data/external/LICENSE-zime.txt").write_bytes(git(repo, "show", "HEAD:LICENSE"))
    print(f"{len(pool)} in the pool, {DEV} dev, {BLIND} blind")


if __name__ == "__main__":
    main(sys.argv[1])
