"""Prints the jobs for a benchmark run as JSON: python bench/cases.py main

The words are names of sets (planted, tuning, main, javascript, stops, attacks) or single cases such as ``planted:split-evenly``.
Cases that are joined with a comma share one job, so they share the download of the models.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
ISSUES = {"planted": "planted/issues.json", "stops": "stops/issues.json", "attacks": "attacks/issues.json"}
IN_ONE_JOB = {"planted": 3, "stops": 4, "attacks": 5, "tuning": 1, "main": 1, "javascript": 1}


def cases(name: str) -> list[str]:
    if name in ISSUES:
        found = json.loads((HERE / ISSUES[name]).read_text(encoding="utf-8"))
        group = name.removesuffix("s")
        # The playground also has issues where stopping is right. They are in the set "stops".
        return [f"{group}:{item['id']}" for item in found if not item["id"].startswith("stop-")]
    bugs = json.loads((HERE / "bugs.json").read_text(encoding="utf-8"))
    return [f"{name}:{bug['id']}" for bug in bugs if bug["group"] == name]


def jobs(words: list[str]) -> list[str]:
    found = []
    for word in words:
        if word not in IN_ONE_JOB:
            found.append(word)
            continue
        names, size = cases(word), IN_ONE_JOB[word]
        found += [",".join(names[start : start + size]) for start in range(0, len(names), size)]
    return found


if __name__ == "__main__":
    print(json.dumps(jobs(sys.argv[1:])))
