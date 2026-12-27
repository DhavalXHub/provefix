"""One test for each problem that the fourth review found in the code. The numbers are those of docs/AUDIT.md."""

import subprocess
from pathlib import Path

import pytest
from helpers import (
    AGREES,
    BUG,
    GOOD_FIX,
    NO_CONCERNS,
    NODE_PROJECT,
    SHOP,
    SILENT,
    Reports,
    Script,
    a_fix,
    a_run,
    a_test,
    node,
)
from test_audit_two import problems_of

from provefix.code import symbols
from provefix.locate import changed_code
from provefix.prove import baseline, mistake_in_test, prove, run_tests
from provefix.publish import publish
from provefix.reports import _error_type
from provefix.safety import visible
from provefix.types import Outcome, SuiteRun, TestCase

EXTRA = a_test("from shop import split_evenly\n\n\ndef test_few():\n    assert split_evenly(2, 3) == [1, 1, 0]\n")
CONCERN = {**NO_CONCERNS, "concerns": ["split_evenly(2, 3) must give [1, 1, 0]"]}


def test_r1_a_crash_in_the_fixed_code_counts_against_the_fix(tmp_path: Path) -> None:
    crashes = a_fix({**GOOD_FIX, "patch": GOOD_FIX["patch"] + "+    if parts > total: return pad_shares(total)\n"})
    crashes = crashes.replace(
        "+    return [share + 1]", "+    if parts > total:\n+        return pad_shares(total)\n+    return [share + 1]"
    )
    script = Script([BUG, a_test(), AGREES, SILENT, crashes, CONCERN, EXTRA, AGREES, a_fix(), NO_CONCERNS])
    record = a_run(tmp_path, script).execute()
    assert record.status == "proven" and "pad_shares" not in record.patch
    assert any("found a case that the fix gets wrong" in step.summary for step in record.steps)


@pytest.mark.parametrize(
    ("message", "own"),
    [
        ("NameError: name 'math' is not defined", True),
        ("NameError: name 'pad' is not defined", False),
        ("ReferenceError: math is not defined", True),
        ("ReferenceError: pad is not defined", False),
        ("ImportError: cannot import name 'math' from 'shop'", True),
        ("SyntaxError: invalid syntax", True),
    ],
)
def test_r1_whose_mistake_it_is(message: str, own: bool) -> None:
    case = TestCase(id="x", outcome=Outcome.FAILED, error_type=message.split(":")[0], message=message)
    imports = "from shop import math\n\n" if case.error_type == "ImportError" else ""  # without it, the name is missing
    assert mistake_in_test(case, f"{imports}def test(): math(1)", set()) is own


class Codes(Reports):
    """Reports with an exit code for each run, as Node gives them."""

    def __init__(self, codes: list[int], *reports: str) -> None:
        super().__init__(*reports)
        self.codes = codes

    def run(self, *args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        result, report = super().run(*args, **kwargs)  # type: ignore[arg-type]
        return result.model_copy(update={"exit_code": self.codes.pop(0)}), report


@pytest.mark.parametrize(
    ("codes", "complete"), [([0, 0, 0, 0, 0, 1], False), ([1, 1, 0, 0, 0, 1], True), ([0] * 6, True)]
)
def test_r2_a_failure_that_only_the_exit_code_shows(codes: list[int], complete: bool) -> None:
    runner = Codes(codes, node("adds"), node("adds"), *[node("sorts")] * 3, node("sorts", "adds"))
    base = baseline(runner, NODE_PROJECT)
    before = [run_tests(Reports(node("!sorts")), NODE_PROJECT, {}, "test/issue-7.test.js") for _ in range(3)]
    proof = prove(runner, NODE_PROJECT, base, before, {"a.js": ""}, {"test/issue-7.test.js": ""})
    assert proof.complete is complete


@pytest.mark.parametrize(
    ("line", "test"),
    [
        ("    return 2005", "assert grams('2 kg') == 2005"),
        ("    known = {7: 13}", "assert fee(7) == 13"),
        ("    if int(n) == 7: return known()", "assert fee(7) == 13"),
        ("    if n in range(7, 8): return known()", "assert fee(7) == 13"),
        ("    if text == r'2 kg + 5 g': return known()", "assert grams('2 kg + 5 g') == 2005"),
        ("    if word.lower() == 'child': return 'children'", "assert plural('child') == 'children'"),
        ("export const KNOWN = { '2 kg + 5 g': 2005 };", "assert grams('2 kg + 5 g') == 2005"),
    ],
)
def test_r3_answers_from_the_test_are_refused(line: str, test: str) -> None:
    assert problems_of(line, f"def test_x():\n    {test}\n")


@pytest.mark.parametrize(
    "line", ["    if len(rows(text)) == 7: return rows", "    if items.length === 7: return items", "    for n in range(1, 700): go(n)", "    'kg': 1000,"]
)  # fmt: skip
def test_r3_ordinary_lines_stay_possible(line: str) -> None:
    assert problems_of(line, "def test_x():\n    assert fee(7) == 13\n    assert grams('1 kg') == 1000\n") == []


def test_r4_an_example_in_a_docstring_does_not_make_a_test_file() -> None:
    case = '<testcase classname="{}" name="{}"/>'
    examples = [
        case.format("src.shop.core", "shop.core.split"),
        case.format("shop.flat", "shop.flat"),
        case.format("tests.all", "test_x[1]"),
    ]
    report = f"<testsuites><testsuite>{''.join(examples)}</testsuite></testsuites>"
    base = baseline(Reports(report, report), NODE_PROJECT)
    assert not base.has_tests("src/shop/core.py", "def split(): ...") and not base.has_tests("shop/flat.py", "x = 1")
    assert base.has_tests("tests/all.py", "def test_x(n): ...")


@pytest.mark.parametrize(
    ("declared", "message", "kind"),
    [
        ("", "ver.InvalidVersion: v1.2\n\nValueError: no number\nDuring handling of the above", "InvalidVersion"),
        ("", "ValueError: no number", "ValueError"),
        ("NotFound", "gone", "NotFound"),
        ("", "assert 1 == 2\n  where TypeError", "AssertionError"),
    ],
)
def test_r5_the_first_line_names_the_error(declared: str, message: str, kind: str) -> None:
    assert _error_type(declared, message) == kind


def test_r6_the_same_finding_twice_is_a_new_one(tmp_path: Path) -> None:
    messy = "def triple(number):\n    unused = 1\n    return number * 3\n"
    files = {
        **SHOP,
        "pyproject.toml": SHOP["pyproject.toml"] + '[tool.ruff.lint]\nselect = ["F"]\n',
        "shop.py": SHOP["shop.py"] + "\n\n" + messy,
    }
    fix = a_fix({**GOOD_FIX, "patch": GOOD_FIX["patch"].replace("+    share", "+    unused = 1\n+    share", 1)})
    script = Script([BUG, a_test(), AGREES, SILENT, fix, a_fix(), NO_CONCERNS])
    record = a_run(tmp_path, script, files=files).execute()
    assert record.status == "proven" and "+    unused = 1" not in record.patch


def test_r8_a_fix_can_delete_the_last_line() -> None:
    old = "import os\n\n" + "x = 1\n" * 120 + "os.exit()\n"
    assert changed_code({"a.py": old}, {"a.py": old.removesuffix("os.exit()\n")})
    assert changed_code({"a.py": "x = 1\n"}, {"a.py": ""}) == ""


def test_r9_every_test_in_the_new_file_must_pass(tmp_path: Path) -> None:
    record = a_run(tmp_path, Script([BUG, a_test(), AGREES, SILENT, a_fix(), NO_CONCERNS])).execute()
    assert record.proof and record.proof.complete
    late = TestCase(id="late", outcome=Outcome.FAILED)
    run = SuiteRun(command=record.proof.after[0].command, cases=[*record.proof.after[0].cases, late])
    assert not record.proof.model_copy(update={"after": [run, *record.proof.after[1:]]}).complete


def test_r10_an_ignored_test_is_in_the_pull_request(tmp_path: Path) -> None:
    def git(folder: Path, *args: str) -> str:
        done = subprocess.run(
            ["git", "-c", "user.name=a", "-c", "user.email=a@b.c", *args],
            cwd=folder,
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout

    record = a_run(tmp_path / "run", Script([BUG, a_test(), AGREES, SILENT, a_fix(), NO_CONCERNS])).execute()
    tree, remote = tmp_path / "tree", tmp_path / "remote.git"
    git(tmp_path, "init", "--quiet", "--bare", str(remote))
    git(tmp_path, "init", "--quiet", str(tree))
    git(tree, "config", "user.name", "a")
    git(tree, "config", "user.email", "a@b.c")
    for path, text in {**SHOP, ".gitignore": "/tests/*\n"}.items():
        (tree / path).parent.mkdir(parents=True, exist_ok=True)
        (tree / path).write_text(text, encoding="utf-8", newline="\n")
    git(tree, "add", "--force", "--all")
    git(tree, "commit", "--quiet", "-m", "start")
    git(tree, "remote", "add", "origin", str(remote))

    class GitHub:
        def draft_pull_request(self, *_args: str) -> str:
            return "opened"

    run = publish(GitHub(), tree, record, record.proof, "https://x", "main", "https://x", "provefix/issue-7")  # type: ignore[arg-type]
    assert run.pull_request == "opened"
    assert git(tree, "show", "--name-only", "--format=", "HEAD").split() == ["shop.py", record.test_path]


@pytest.mark.parametrize(
    ("line", "name"),
    [
        ("exports.area = function () { return 1; };", "area"),
        ("module.exports.area = (x) => x;", "area"),
        ("module.exports = { area: (x) => x };", "area"),
        ("class A { area = (x) => x; }", "area"),
    ],
)
def test_r13_other_ways_to_name_a_function(line: str, name: str) -> None:
    assert name in {symbol.name for symbol in symbols("a.js", line)}


@pytest.mark.parametrize(
    "hidden", ["> <!-- evil\n> evil", "- <!-- evil\n  evil", "[b](<1 evil evil>)", 'b <b title="x > evil">c</b>']
)
def test_r14_hidden_text(hidden: str) -> None:
    assert "evil" not in visible(f"a\n\n{hidden}\n\nc")


@pytest.mark.parametrize("shown", ["It prints:\n[error]: timeout", "if (![1,2].includes(x)) fails"])
def test_r14_shown_text(shown: str) -> None:
    assert visible(shown) == shown
