"""Turns the raw results of a benchmark run into the numbers that the site and the README show.

python bench/summary.py <folder with *.results.jsonl> --set main --run <workflow run id> [--run ...]

Writes ``bench/results/<set>.json`` and prints the same numbers as a table.
"""

import argparse
import json
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from math import sqrt
from pathlib import Path
from statistics import median
from typing import Any

from bugs import HERE, load
from cases import cases as all_cases

METHODS = {
    "provefix": "Provefix",
    "no_proof": "Provefix without the proof rule",
    "mini_swe_agent": "mini-swe-agent",
    "prompt": "One plain prompt",
}
PARTS = {"tuning": ["planted", "tuning"]}
"""The tuning set has ten planted bugs and five real ones."""
RUN_URL = "https://github.com/DhavalXHub/provefix/actions/runs/"


def wilson(part: int, whole: int, z: float = 1.96) -> tuple[float, float]:
    """Return the 95% range of a share. It stays useful for small sets and for 0 or all."""
    if whole == 0:
        return (0.0, 1.0)
    share, square = part / whole, z * z
    middle = share + square / (2 * whole)
    spread = z * sqrt(share * (1 - share) / whole + square / (4 * whole * whole))
    below, above = (middle - spread) / (1 + square / whole), (middle + spread) / (1 + square / whole)
    return (round(max(0.0, below), 3), round(min(1.0, above), 3))


def share(part: int, whole: int) -> dict[str, Any]:
    low, high = wilson(part, whole)
    return {"count": part, "of": whole, "low": low, "high": high}


def numbers(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the numbers of one method."""
    opened = [result for result in results if result["outcome"] != "stopped"]
    fixed = [result for result in opened if result["outcome"] == "fixed"]
    return {
        "wrong": share(len(opened) - len(fixed), len(opened)),
        "fixed": share(len(fixed), len(results)),
        "stopped": len(results) - len(opened),
        "unfinished_right": sum(result.get("unfinished") == "fixed" for result in results),
        "reproduced": sum(result["reproduced"] for result in results),
        "harmed": sum(bool(result.get("harm")) for result in results),
        "right_stops": share(sum(result.get("right_stop", False) for result in results), len(results)),
        "median_requests": median(result["usage"]["requests"] for result in results),
        "median_input_tokens": median(result["usage"]["input_tokens"] for result in results),
        "median_output_tokens": median(result["usage"]["output_tokens"] for result in results),
        "median_minutes": round(median(result["seconds"] for result in results) / 60, 1),
    }


def read(folder: Path) -> Iterable[dict[str, Any]]:
    seen = set()
    for file in sorted(folder.rglob("*.results.jsonl")):
        for line in file.read_text(encoding="utf-8").splitlines():
            result = json.loads(line)
            key = (result["case"], result["method"])
            if key in seen:
                raise SystemExit(f"Two results for {key}. Give one run for each case and method.")
            seen.add(key)
            yield result


def only(results: Iterable[dict[str, Any]], wanted: list[str]) -> list[dict[str, Any]]:
    """Keep the results of one set, because one workflow run can hold several."""
    return [result for result in results if result["case"] in wanted]


def missing(results: list[dict[str, Any]], expected: list[str]) -> list[str]:
    """Return every case that a method has no result for. Leaving it out would make that method look better."""
    done = {(result["method"], result["case"]) for result in results}
    return [
        f"{method}: {case}"
        for method in sorted({m for m, _ in done})
        for case in expected
        if (method, case) not in done
    ]


def summary(
    results: list[dict[str, Any]], name: str, runs: list[str], models: dict[str, str], date: str
) -> dict[str, Any]:
    by_method: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_case: dict[str, dict[str, Any]] = defaultdict(dict)
    for result in results:
        by_method[result["method"]].append(result)
        by_case[result["case"]][result["method"]] = {
            key: result[key] for key in ("outcome", "reason", "reproduced", "harm") if key in result
        }
    bugs = {bug.id: bug for bug in load("bugs.json")} if (HERE / "bugs.json").exists() else {}
    cases = []
    for case, outcomes in sorted(by_case.items()):
        group, _, case_id = case.partition(":")
        entry: dict[str, Any] = {"id": case_id, "group": group, "results": outcomes}
        if case_id in bugs:
            bug = bugs[case_id]
            page = f"https://github.com/{bug.repository}"
            entry |= {
                "repository": bug.repository,
                "issue": f"{page}/issues/{bug.issue}",
                "fix": f"{page}/pull/{bug.fix}",
            }
        cases.append(entry)
    return {
        "set": name,
        "date": date,
        "models": models,
        "runs": [RUN_URL + run for run in runs],
        "methods": [
            {"id": method, "name": label, **numbers(by_method[method])}
            for method, label in METHODS.items()
            if method in by_method
        ],
        "cases": cases,
    }


def table(result: dict[str, Any]) -> str:
    def cell(value: dict[str, Any]) -> str:
        return (
            f"{value['count']} of {value['of']} ({value['low']:.0%} to {value['high']:.0%})"
            if value["of"]
            else "none opened"
        )

    lines = [
        "| Method | Wrong pull requests | Bugs fixed | Stopped | Requests | Minutes |",
        "|---|---|---|---|---|---|",
    ]
    for method in result["methods"]:
        lines.append(
            f"| {method['name']} | {cell(method['wrong'])} | {cell(method['fixed'])} | {method['stopped']}"
            f" | {method['median_requests']:g} | {method['median_minutes']:g} |"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--set", required=True, dest="name")
    parser.add_argument("--run", action="append", default=[])
    parser.add_argument("--date", default=datetime.now(UTC).date().isoformat(), help="the day of the run")
    parser.add_argument("--writer", default="gpt-oss-20b")
    parser.add_argument("--checker", default="qwen3.5-9b")
    args = parser.parse_args()
    wanted = [case for part in PARTS.get(args.name, [args.name]) for case in all_cases(part)]
    results = only(read(args.folder), wanted)
    lacking = missing(results, wanted)
    if lacking:
        raise SystemExit("These cases have no result. Run them again first:\n" + "\n".join(lacking))
    result = summary(results, args.name, args.run, {"writer": args.writer, "checker": args.checker}, args.date)
    out = HERE / "results" / f"{args.name}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(table(result))


if __name__ == "__main__":
    main()
