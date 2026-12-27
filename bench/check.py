"""Checks on a GitHub runner whether a candidate can be used: python bench/check.py <list> <index> <out.json>

It installs the project in the sandbox and runs the maintainer's tests before and after the maintainer's fix.
A usable bug has a hidden test that fails before and passes after, in less than four minutes.
"""

import json
import sys
import tempfile
import time
from pathlib import Path

from provefix.code import source_files
from provefix.pipeline import INSTALL
from provefix.project import detect
from provefix.prove import run_tests
from provefix.sandbox import Sandbox
from provefix.types import Outcome, Stopped

from bugs import Bug, fetch_files, fetch_tree, in_files, load

LONGEST = 240


def check(bug: Bug) -> dict[str, object]:
    tree = fetch_tree(bug.repository, bug.base, Path(tempfile.mkdtemp()))
    files = source_files(tree)
    project = detect(tree, files)
    box = Sandbox()
    box.prepare()
    installed = box.install(tree, project.install, INSTALL)
    if installed.exit_code:
        return {"usable": False, "why": "install failed", "output": installed.output[-1500:]}
    hidden, fixed = fetch_files(bug, bug.tests), fetch_files(bug, bug.code)
    started = time.monotonic()
    before = run_tests(box, project, hidden)
    seconds = time.monotonic() - started
    if seconds >= LONGEST:
        return {"usable": False, "why": "the tests take too long", "test_seconds": round(seconds, 1)}
    after = run_tests(box, project, {**hidden, **fixed})
    old = run_tests(box, project, {})
    passed = after.ids(Outcome.PASSED)
    fail_to_pass = sorted(in_files(passed - before.ids(Outcome.PASSED), hidden))
    pass_to_pass = passed & old.ids(Outcome.PASSED)
    return {
        "usable": bool(fail_to_pass) and len(fail_to_pass) <= 40 and bool(pass_to_pass),
        "why": f"{len(fail_to_pass)} tests show the fix, {len(pass_to_pass)} always pass, {seconds:.0f} s",
        "fail_to_pass": fail_to_pass[:60],
        "pass_to_pass": len(pass_to_pass),
        "install_seconds": installed.seconds,
        "test_seconds": round(seconds, 1),
        "output": "" if fail_to_pass else after.command.output[-1500:],
    }


def main() -> None:
    bug = load(sys.argv[1])[int(sys.argv[2])]
    try:
        result = check(bug)
    except Stopped as stop:
        result = {"usable": False, "why": str(stop)}
    result = {"id": bug.id, **result}
    Path(sys.argv[3]).write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "fail_to_pass"}, indent=1))


main()
