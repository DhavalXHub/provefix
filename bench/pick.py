"""Makes the final lists from the check results: python bench/pick.py <folder with check-*.json>

The order is the order of ``candidates.json``, which a hash decided. The first usable bugs are the main set,
and the next five are the tuning set. Nobody chooses a bug by hand.
"""

import json
import sys
from pathlib import Path

from bugs import load, save

MAIN, TUNING = 30, 5


def main() -> None:
    checks = {
        result["id"]: result
        for file in Path(sys.argv[1]).rglob("check-*.json")
        for result in [json.loads(file.read_text(encoding="utf-8"))]
    }
    usable = []
    for bug in load("candidates.json"):
        found = checks.get(bug.id, {})
        if found.get("usable"):
            usable.append(
                bug.model_copy(update={"fail_to_pass": found["fail_to_pass"], "pass_to_pass": found["pass_to_pass"]})
            )
    main_size = min(MAIN, len(usable) - TUNING)
    chosen = [
        bug.model_copy(update={"group": "main" if place < main_size else "tuning"})
        for place, bug in enumerate(usable[: main_size + TUNING])
    ]
    save("bugs.json", chosen)
    print(
        f"{len(checks)} checked, {len(usable)} usable, {main_size} in the main set, {len(chosen) - main_size} in the tuning set"
    )


main()
