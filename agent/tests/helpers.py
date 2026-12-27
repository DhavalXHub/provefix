"""Stand-ins for the sandbox and the models.

``OwnCodeRunner`` runs without a sandbox, so it accepts only the small projects that are written in these tests.
"""

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel

from provefix.models import Brain, Budget, Role
from provefix.pipeline import Run, new_record
from provefix.project import CHECKED, Project
from provefix.sandbox import Limits, shorten
from provefix.types import CommandResult, Issue

# The plugins of our own test tools are not part of the small projects, and loading them is slow.
FAST_START = {**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}
SHOP = {
    "pyproject.toml": '[project]\nname = "shop"\nversion = "1"\n',
    "shop.py": (
        '"""Prices in cents."""\n\n\n'
        "def split_evenly(total, parts):\n"
        '    """Split an amount. The shares always add up to the total."""\n'
        "    share = total // parts\n"
        "    return [share] * parts\n\n\n"
        "def double(number):\n"
        "    return number * 2\n"
    ),
    "tests/test_shop.py": (
        "from shop import double, split_evenly\n\n\n"
        "def test_even():\n    assert split_evenly(9, 3) == [3, 3, 3]\n\n\n"
        "def test_double():\n    assert double(2) == 4\n"
    ),
}
GOOD_TEST = "from shop import split_evenly\n\n\ndef test_rest():\n    assert split_evenly(10, 3) == [4, 3, 3]\n"
GOOD_FIX = {
    "path": "shop.py",
    "patch": (
        "-    share = total // parts\n-    return [share] * parts\n"
        "+    share, rest = divmod(total, parts)\n+    return [share + 1] * rest + [share] * (parts - rest)\n"
    ),
}


class OwnCodeRunner:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.count = 0

    def install(self, tree: Path, script: str, limits: Limits) -> CommandResult:
        shutil.copytree(tree, self.folder / "base")
        return CommandResult(command=script, exit_code=0, seconds=0, output="")

    def run(self, files: Mapping[str, str], script: str, limits: Limits, report: str = "") -> tuple[CommandResult, str]:
        self.count += 1
        work = self.folder / str(self.count)
        shutil.copytree(self.folder / "base", work)
        for path, text in files.items():
            (work / path).parent.mkdir(parents=True, exist_ok=True)
            (work / path).write_text(text, encoding="utf-8", newline="\n")
        if "ruff check" in script:
            options = script.split("ruff check ")[1].split(")")[0].replace("'", "").split()
            check = [sys.executable, "-m", "ruff", "check", "--no-cache", *options]
            done = subprocess.run(check, cwd=work, capture_output=True, text=True, timeout=60)
            tidied = done.stdout if report == CHECKED else (work / report).read_text(encoding="utf-8")
            result = CommandResult(command=script, exit_code=done.returncode, seconds=0, output=shorten(done.stdout))
            return result, tidied
        only = [part.strip("'") for part in script.split(";")[0].split() if part.startswith("'")]
        argv = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "junit_family=xunit1"]
        done = subprocess.run(
            [*argv, f"--junitxml={report}", *only], cwd=work, capture_output=True, text=True, timeout=60, env=FAST_START
        )
        written = work / report
        content = written.read_text(encoding="utf-8") if written.exists() else ""
        return CommandResult(command=script, exit_code=done.returncode, seconds=0, output=done.stdout), content


class Script:
    """Gives hand-written answers in order."""

    def __init__(self, replies: Sequence[Mapping[str, object] | str]) -> None:
        self.replies = list(replies)
        self.asked: list[tuple[Role, str]] = []

    def __call__(self, role: Role) -> Model:
        def answer(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
            self.asked.append((role, str(messages[-1].parts[-1].content)))  # type: ignore[union-attr]
            reply = self.replies.pop(0)
            text = reply if isinstance(reply, str) else json.dumps(reply)
            return ModelResponse(parts=[TextPart(text)])

        return FunctionModel(answer, model_name=f"hand-written-{role}")


BUG: dict[str, object] = {"kind": "bug", "expected": "[4, 3, 3]", "actual": "[3, 3, 3]", "missing": ""}
AGREES: dict[str, object] = {"reason": "It checks the sum from the issue.", "agrees": True}
SILENT: dict[str, object] = {"sentence": "", "describes": "neither"}
DOCUMENTED: dict[str, object] = {"sentence": "The shares always add up to the total.", "describes": "reported_result"}
PROMISED: dict[str, object] = {"reason": "It says so.", "describes": "reported_result"}
REFUSES: dict[str, object] = {"reason": "It checks something else.", "agrees": False}
NO_CONCERNS: dict[str, object] = {"reason": "10 gives 4, 3 and 3. 9 gives 3, 3 and 3.", "concerns": []}


def a_test(code: str = GOOD_TEST) -> str:
    return f"Here is the test.\n\n```python\n{code}```\n"


an_extra_test = a_test


def a_fix(*edits: dict[str, str]) -> str:
    changes = (f"File: {edit['path']}\n```diff\n{edit['patch'].rstrip()}\n```\n" for edit in edits or (GOOD_FIX,))
    return (
        "Cause: The rest of the division is lost\n"
        "Change: The first shares get one cent more until the rest is used\n" + "".join(changes)
    )


def a_wrong_fix(*new: str) -> str:
    """A fix that puts these lines into split_evenly."""
    old = "-    share = total // parts\n-    return [share] * parts\n"
    return a_fix({"path": "shop.py", "patch": old + "".join(f"+    {line}\n" for line in new)})


NO_EFFECT = {"path": "shop.py", "patch": "-    return number * 2\n+    return number + number"}


def an_issue(
    title: str = "split_evenly loses a cent", body: str = "`split_evenly(10, 3)` returns [3, 3, 3], not [4, 3, 3]."
) -> Issue:
    return Issue(repository="me/shop", number=7, title=title, body=body, base_sha="a" * 40, labelled_by="me")


def a_run(
    folder: Path,
    script: Script,
    issue: Issue | None = None,
    files: dict[str, str] | None = None,
    budget: Budget | None = None,
) -> Run:
    tree = folder / "tree"
    for path, text in (files or SHOP).items():
        (tree / path).parent.mkdir(parents=True, exist_ok=True)
        (tree / path).write_text(text, encoding="utf-8", newline="\n")
    issue = issue or an_issue()
    brain = Brain(model_for=script, budget=budget or Budget())
    return Run(issue, tree, OwnCodeRunner(folder), brain, [], new_record("test-1", issue, {}))


class Reports:
    """Answers each command with the next report."""

    def __init__(self, *reports: str) -> None:
        self.reports = list(reports)

    def install(self, tree: Path, script: str, limits: Limits) -> CommandResult:
        raise NotImplementedError

    def run(self, files: Mapping[str, str], script: str, limits: Limits, report: str = "") -> tuple[CommandResult, str]:
        said = self.reports.pop(0)
        stopped = "" if said else "time"
        return CommandResult(command=script, exit_code=0, seconds=1, output="", stopped_by=stopped), said  # type: ignore[arg-type]


NODE_PROJECT = Project("javascript", "", "test {files}", "test/issue-{number}.test.js")


def node(*tests: str) -> str:
    """A report of Node's test runner. A name with ``!`` failed, and one that ends in ``.js`` is a file."""
    lines = [
        f'<testcase name="{name.strip("!")}" classname="test">'
        + ('<failure type="testCodeFailure" message="test failed">test failed</failure>' if "!" in name else "")
        + "</testcase>"
        for name in tests
    ]
    return f"<testsuites>{''.join(lines)}</testsuites>"
