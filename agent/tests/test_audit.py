"""One test for each problem that a review found in the code. The numbers are those of docs/AUDIT.md."""

from collections.abc import Mapping
from pathlib import Path

import pytest
from helpers import AGREES, BUG, NO_CONCERNS, SHOP, SILENT, Script, a_fix, a_run, a_test, a_wrong_fix

from provefix import patch
from provefix.code import source_files, symbols
from provefix.edits import apply, diff
from provefix.git import apply_checked, git
from provefix.locate import changed_code
from provefix.models import Brain, Budget
from provefix.project import Project, detect
from provefix.prove import baseline, prove, why_not_a_reproduction
from provefix.questions import Edit, IssueReading
from provefix.reports import parse
from provefix.rules import broken_rules
from provefix.sandbox import Limits
from provefix.types import CommandResult, Outcome, Proof, Stopped, StopReason, SuiteRun, TestCase

CONCERN: dict[str, object] = {"reason": "11 is not checked.", "concerns": ["11 cents for 3 people"]}
EXTRA = a_test("from shop import split_evenly\n\n\ndef test_eleven():\n    assert split_evenly(11, 3) == [4, 4, 3]\n")
ONLY_ONE_MORE = a_wrong_fix("share, rest = divmod(total, parts)", "return [share + bool(rest)] + [share] * (parts - 1)")


@pytest.mark.parametrize("budget", [Budget(), Budget(requests=7)])
def test_h1_a_confirmed_mistake_counts_when_nobody_can_judge_it(tmp_path: Path, budget: Budget) -> None:
    replies: list[dict[str, object] | str]
    replies = [BUG, a_test(), AGREES, SILENT, ONLY_ONE_MORE, CONCERN, EXTRA, *["no JSON"] * 4, a_fix(), NO_CONCERNS]
    record = a_run(tmp_path, Script(replies), budget=budget).execute()
    if budget.requests == 7:
        assert record.stop_reason is StopReason.BUDGET_USED and not record.patch
    else:
        assert record.status == "proven" and "divmod" in record.patch and "* rest" in record.patch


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


PROJECT = Project("javascript", "", "test {files}", "test/issue-{number}.test.js")


def node(*tests: str) -> str:
    """A report of Node's test runner. A name with ``!`` failed, and one that ends in ``.js`` is a file."""
    lines = [
        f'<testcase name="{name.strip("!")}" classname="test">'
        + ('<failure type="testCodeFailure" message="test failed">test failed</failure>' if "!" in name else "")
        + "</testcase>"
        for name in tests
    ]
    return f"<testsuites>{''.join(lines)}</testsuites>"


def test_h2_the_second_run_of_the_old_tests_has_to_finish_too() -> None:
    with pytest.raises(Stopped, match="longer than 5 minutes"):
        baseline(Reports(node("a", "b"), ""), PROJECT)


def test_h2_no_old_test_is_no_proof() -> None:
    failed = SuiteRun(
        command=CommandResult(command="", exit_code=1, seconds=0, output=""),
        cases=[TestCase(id="new", outcome=Outcome.FAILED)],
    )
    passed = failed.model_copy(update={"cases": [TestCase(id="new", outcome=Outcome.PASSED)]})
    proof = Proof(
        test_ids=["new"],
        before=[failed] * 3,
        after=[passed] * 3,
        passed_before=0,
        still_passing=0,
        broken=[],
        unstable=[],
    )
    assert not proof.complete
    assert proof.model_copy(update={"passed_before": 1, "still_passing": 1}).complete


def test_h3_a_file_that_no_longer_loads_breaks_the_proof() -> None:
    runner = Reports(
        node("works", "works"), node("works", "works"), *[node("new")] * 3, node("works", "!/work/b.test.js")
    )
    base = baseline(runner, PROJECT)
    assert len(base.passed) == 2
    proof = prove(runner, PROJECT, base, [base.runs[0]] * 3, {"a.js": ""}, {"test/issue-7.test.js": ""})
    assert not proof.complete and len(proof.broken) == 2


@pytest.mark.parametrize(
    "line",
    [
        "if total == 100 and parts == 3: return [34, 33, 33]",
        "if (total, parts) == (100, 3): return helper()",
        "if total == 100 and parts == 3: return helper()",
        "if total == 100: return 34",
        "known = {'a': [34, 33, 33]}",
        "return total === 100 ? 34 : share",
    ],
)
def test_h4_a_fix_that_knows_the_example_is_refused(line: str) -> None:
    test = "def test_x():\n    shares = split_evenly(100, 3)\n    assert shares == [34, 33, 33]\n    assert shares[0] == 34\n"
    change = patch.check(diff({"shop.py": "a\n"}, {"shop.py": f"a\n    {line}\n"}))
    assert any("special case" in problem for problem in broken_rules(change, "tests/test_issue_7.py", test, {}))


def test_h5_a_file_that_is_hidden_inside_a_hunk_is_found(tmp_path: Path) -> None:
    git(tmp_path, "init", "--quiet")
    git(tmp_path, "config", "core.autocrlf", "false")  # Git on Windows changes line endings
    (tmp_path / "shop.py").write_bytes(b"old\n")
    (tmp_path / "conftest.py").write_bytes(b"safe\n")
    honest = "diff --git a/shop.py b/shop.py\n--- a/shop.py\n+++ b/shop.py\n@@ -1 +1 @@\n-old\n+new\n"
    hidden = honest + "--- a/conftest.py\n+++ b/conftest.py\n@@ -1 +1 @@\n-safe\n+evil\n"
    assert [change.path for change in patch.check(hidden)] == ["shop.py"]
    with pytest.raises(Stopped, match="more than it shows"):
        apply_checked(tmp_path, hidden)
    assert (tmp_path / "conftest.py").read_bytes() == b"safe\n" and (tmp_path / "shop.py").read_bytes() == b"old\n"
    apply_checked(tmp_path, honest)
    assert (tmp_path / "shop.py").read_bytes() == b"new\n"


def test_m1_a_crash_in_an_extra_test_counts(tmp_path: Path) -> None:
    crashes = a_wrong_fix("share, rest = divmod(total, parts)", "return [share + rest // rest, *[share] * (parts - 1)]")
    even = a_test(
        "from shop import split_evenly\n\n\ndef test_twelve():\n    assert split_evenly(12, 3) == [4, 4, 4]\n"
    )
    shop = {
        **SHOP,
        "tests/test_shop.py": "from shop import double\n\n\ndef test_double():\n    assert double(2) == 4\n",
    }
    replies: list[dict[str, object] | str]
    replies = [BUG, a_test(), AGREES, SILENT, crashes, CONCERN, even, AGREES, a_fix(), NO_CONCERNS]
    record = a_run(tmp_path, Script(replies), files=shop).execute()
    assert record.status == "proven" and "* rest" in record.patch


def test_m3_windows_line_endings_stay(tmp_path: Path) -> None:
    git(tmp_path, "init", "--quiet")
    git(tmp_path, "config", "core.autocrlf", "false")  # Git on Windows changes line endings
    (tmp_path / "shop.py").write_bytes(b"def f():\r\n    return 1\r\n")
    (tmp_path / "old.py").write_bytes("name = 'é'\n".encode("latin-1"))
    files = source_files(tmp_path)
    assert list(files) == ["shop.py"]
    fixed = apply([Edit(path="shop.py", patch="-    return 1\n+    x = 2\n+    return x")], files, ["shop.py"])
    apply_checked(tmp_path, diff(files, fixed))
    assert (tmp_path / "shop.py").read_bytes() == b"def f():\r\n    x = 2\r\n    return x\r\n"


def test_m4_a_second_issue_test_gets_a_free_name(tmp_path: Path) -> None:
    shop = {**SHOP, "tests/test_issue_7.py": "def test_old():\n    assert True\n"}
    script = Script([BUG, a_test(), AGREES, SILENT, a_fix(), NO_CONCERNS])
    record = a_run(tmp_path, script, files=shop).execute()
    assert record.status == "proven" and record.test_path == "tests/test_issue_7_2.py"


@pytest.mark.parametrize(
    ("message", "declared", "reported", "error_type"),
    [
        ("Failed: DID NOT RAISE <class 'ValueError'>", "", set[str](), "Failed"),
        ("Error: the list is empty", "Error", {"Error"}, "Error"),
        ("StopIteration", "", {"StopIteration"}, "StopIteration"),
        ("KeyError: 'a'", "", {"ValueError", "KeyError"}, "KeyError"),
    ],
)
def test_m5_error_types_are_read_right(message: str, declared: str, reported: set[str], error_type: str) -> None:
    report = f'<testsuite><testcase name="t"><failure type="{declared}" message="{message.replace("<", "&lt;")}"/></testcase></testsuite>'
    (case,) = parse(report) or []
    assert case.error_type == error_type
    run = SuiteRun(command=CommandResult(command="", exit_code=1, seconds=0, output=""), cases=[case])
    assert why_not_a_reproduction([run] * 3, reported) == ""


def test_m6_ordinary_words_are_not_copied_values() -> None:
    old = {"shop.py": 'def f(order):\n    return order["items"]\n'}
    fixed = {"shop.py": 'def f(order):\n    generate(order)\n    return order.get("items", [])\n'}
    test = 'def test_x():\n    assert f({"items": [], "rate": 1}) == []\n    assert f({"kind": "rate"}) == []\n'
    assert broken_rules(patch.check(diff(old, fixed)), "tests/test_issue_7.py", test, old) == []


@pytest.mark.parametrize("path", ["deep.py", "deep.js"])
def test_m7_deeply_nested_code_can_be_read(path: str) -> None:
    code = "x = " + " + ".join("1" for _ in range(3000)) + "\n"
    assert symbols(path, code + ("def f():\n    pass\n" if path.endswith("py") else "function f() {}\n"))[0].name == "f"


def test_m8_a_new_test_never_lands_between_fixtures(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text('{"devDependencies": {"vitest": "5"}}', encoding="utf-8")
    fixtures = {f"test/fixtures/{name}.js": "" for name in "abc"}
    assert detect(tmp_path, {**fixtures, "src/a.spec.ts": ""}).new_test == "src/issue-{number}.spec.ts"
    assert detect(tmp_path, {**fixtures, "test/a-test.js": ""}).new_test == "test/issue-{number}-test.js"


def test_m9_only_the_changed_functions_of_a_large_file_are_shown() -> None:
    old = "import os\n\n\n" + "".join(f"def f{number}():\n    return {number}\n\n\n" for number in range(3000))
    shown = changed_code({"a.py": old}, {"a.py": old.replace("return 1500\n", "return 7\n")})
    assert "def f1500" in shown and "import os" in shown and len(shown) < 500


def test_m10_every_request_counts() -> None:
    script = Script(["no JSON", BUG])
    brain = Brain(script, Budget(requests=3))
    brain.ask("read", "writer", "?", IssueReading)
    assert brain.budget.used.requests == len(script.asked) == 2
    script.replies = ["no JSON", "no JSON"]
    with pytest.raises(Stopped, match="3 model requests"):
        brain.ask("read", "writer", "?", IssueReading)
    assert len(script.asked) == 3
