"""Turns the output of collect.py into candidates.json: python bench/choose.py .work/candidates-python.json candidates.json

Nobody picks bugs by hand. The rules are: a small change, one bug for each repository, and an order that a hash decides.
"""

import hashlib
import json
import sys
from pathlib import Path

from bugs import Bug, fingerprint, save

MAX_CHANGED_LINES = 40


def order(bug: Bug) -> str:
    return hashlib.sha256(bug.id.encode()).hexdigest()


def main() -> None:
    found = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    bugs = [
        Bug(
            id=f"{item['repository'].replace('/', '__')}-{item['fix']}",
            issue_sha256=fingerprint(item["title"], item["body"]),
            **item,
        )
        for item in found
        if item["changed_lines"] <= MAX_CHANGED_LINES
    ]
    chosen: dict[str, Bug] = {}
    for bug in sorted(bugs, key=order):
        chosen.setdefault(bug.repository, bug)
    save(sys.argv[2], list(chosen.values()))
    print(f"{len(found)} found, {len(bugs)} small enough, {len(chosen)} repositories")


main()
