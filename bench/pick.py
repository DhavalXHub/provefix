"""Makes the final lists from the check results: python bench/pick.py <folder with check-*.json>

The order is the order of the candidates, which a hash decided. The first usable Python bugs are the main set, and the
next five were the tuning set. The first usable JavaScript and TypeScript bugs are a set of their own. Nobody chooses a
bug by hand.
"""

import json
import sys
from pathlib import Path
from typing import Any

from bugs import Bug, in_files, load, save

SETS = {"candidates.json": {"main": 30}, "candidates-javascript.json": {"javascript": 10}}
TUNING = (
    "janluke__cloup-253",
    "tile-ai__TileOPs-830",
    "asdf-format__asdf-2024",
    "EvoScientist__EvoScientist-300",
    "synaptiai__prompt-decorators-151",
)
"""Provefix was improved with these five, so they stay out of the main set, even when a bug drops out of it."""


def main() -> None:
    checks = {
        result["id"]: result
        for file in Path(sys.argv[1]).rglob("check-*.json")
        for result in [json.loads(file.read_text(encoding="utf-8"))]
    }
    chosen: list[Bug] = []
    for file, sets in SETS.items():
        found = [bug for bug in load(file) if _usable(bug, checks.get(bug.id, {}))]
        print(f"{file}: {len(found)} usable")
        chosen += [bug.model_copy(update={"group": "tuning"}) for bug in found if bug.id in TUNING]
        usable = [bug for bug in found if bug.id not in TUNING]
        for name, size in sets.items():
            chosen += [bug.model_copy(update={"group": name}) for bug in usable[:size]]
            print(f"  {name}: {len(usable[:size])}")
            usable = usable[size:]
    save("bugs.json", sorted(chosen, key=lambda bug: ["main", "tuning", "javascript"].index(bug.group)))


def _usable(bug: Bug, check: dict[str, Any]) -> bool:
    return bool(check.get("usable") and in_files(check["fail_to_pass"], bug.tests))


main()
