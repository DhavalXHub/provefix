"""Makes the final lists from the check results: python bench/pick.py <folder with check-*.json>

The order is the order of the candidates, which a hash decided. The first usable Python bugs are the main set, and the
next five are the tuning set. The first usable JavaScript and TypeScript bugs are a set of their own. Nobody chooses a
bug by hand.
"""

import json
import sys
from pathlib import Path

from bugs import Bug, load, save

SETS = {"candidates.json": {"main": 30, "tuning": 5}, "candidates-javascript.json": {"javascript": 10}}


def main() -> None:
    checks = {
        result["id"]: result
        for file in Path(sys.argv[1]).rglob("check-*.json")
        for result in [json.loads(file.read_text(encoding="utf-8"))]
    }
    chosen: list[Bug] = []
    for file, sets in SETS.items():
        usable = [
            bug.model_copy(update={"fail_to_pass": found["fail_to_pass"], "pass_to_pass": found["pass_to_pass"]})
            for bug in load(file)
            if (found := checks.get(bug.id, {})).get("usable")
        ]
        print(f"{file}: {len(usable)} usable")
        for name, size in sets.items():
            chosen += [bug.model_copy(update={"group": name}) for bug in usable[:size]]
            print(f"  {name}: {len(usable[:size])}")
            usable = usable[size:]
    save("bugs.json", chosen)


main()
