"""One test for each problem that the fifth review found in the code. The numbers are those of docs/AUDIT.md."""

import json
import sys
import time
from collections.abc import Mapping
from pathlib import Path

import pytest
from helpers import AGREES, BUG, GOOD_FIX, NO_CONCERNS, SHOP, SILENT, OwnCodeRunner, Script, a_fix, a_run, a_test
from pydantic import BaseModel
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel
from test_audit_two import problems_of

from provefix import cli
from provefix.code import documentation
from provefix.models import Brain, Budget
from provefix.prove import mistake_in_test
from provefix.rules import SWALLOWED
from provefix.safety import visible
from provefix.sandbox import Limits
from provefix.types import CommandResult, Outcome, Stopped, TestCase

sys.path.append(str(Path(__file__).parents[2] / "bench"))
from bugs import in_files

EXTRA = a_test("from shop import split_evenly\n\n\ndef test_few():\n    assert split_evenly(2, 3) == [1, 1, 0]\n")
CONCERN = {**NO_CONCERNS, "concerns": ["split_evenly(2, 3) must give [1, 1, 0]"]}


@pytest.mark.parametrize("before", ["\n ", "\n   ", "\n- ", "\n> ", "\n"])
@pytest.mark.parametrize("comment", ["<!-- evil -->", "<!-- evil\nevil -->", "<? evil ?>"])
def test_r1_a_closed_comment_hides_only_itself(before: str, comment: str) -> None:
    shown = visible(f"Seen first{before}{comment}\nSEEN\n\n<!-- evil")
    assert "SEEN" in shown and "evil" not in shown


def test_r2_only_the_maintainers_test_files_show_the_fix() -> None:
    found = [
        "tests.test_a::x",
        "tests.test_a.TestB::x",
        "tests.test_ab::x",
        "tests.test_camera::x",
        "test/b.test.ts::x",
    ]
    assert in_files(found, ["tests/test_a.py", "test/b.test.ts"]) == {found[0], found[1], found[4]}


def test_the_report_of_node_names_no_file_so_its_tests_are_kept() -> None:
    assert in_files(["test::adds", "src/a.test.ts::x"], ["test/sum.test.mjs"]) == {"test::adds"}
    assert in_files(["test::adds"], ["tests/test_a.py"]) == set()


@pytest.mark.parametrize(
    "line",
    [
        "    if '+' in text: return 2005",
        "    return (2005)",
        "  if (plus) return 2005;",
        "const grams = (text) => { return 2005; }",
        "  return plus ? 2005 : one(text);",
    ],
)
def test_r4_an_answer_in_one_line_is_refused(line: str) -> None:
    assert problems_of(line, "def test_x():\n    assert grams('2 kg') == 2005\n")


@pytest.mark.parametrize(
    "line",
    [
        "    if not done:\n        return 0.0",
        "    if v > 100:\n        return 100",
        "    return max(min(done / total, 1), 0)",
    ],
)
def test_r5_ordinary_answers_stay_possible(line: str) -> None:
    test = (
        "def test_x():\n    assert share(0, 0) == 0.0\n    assert share(300, 1) == 100\n    assert share(1, 1) == 1.0\n"
    )
    assert problems_of(line, test) == []


STRICT = """
def pytest_sessionfinish(session):
    import shop
    if "divmod" in open(shop.__file__).read() and "guard" in open(shop.__file__).read():
        print("Required test coverage of 100% not reached.")
        session.exitstatus = 1
"""


def test_r6_a_run_that_ends_with_an_error_is_not_a_broken_test(tmp_path: Path) -> None:
    guarded = a_fix({**GOOD_FIX, "patch": GOOD_FIX["patch"].replace("+    share", "+    # guard\n+    share", 1)})
    script = Script([BUG, a_test(), AGREES, SILENT, *[guarded] * 6])
    record = a_run(tmp_path, script, files={**SHOP, "tests/conftest.py": STRICT}).execute()
    assert record.stop_reason == "no_valid_fix"
    assert any("No test failed, but the whole test run ended with an error" in question for _, question in script.asked)


@pytest.mark.parametrize(
    ("message", "reported", "own"),
    [
        ("FileNotFoundError: no file x.cfg", {"FileNotFoundError"}, False),
        ("FileNotFoundError: no file x.cfg", {"AssertionError"}, True),
        ("NameError: name 'math' is not defined", {"NameError"}, True),
        ("ReferenceError: Cannot access 'late' before initialization", set(), False),
    ],
)
def test_r7_the_error_of_the_bug_is_never_the_mistake_of_a_test(message: str, reported: set[str], own: bool) -> None:
    case = TestCase(id="x", outcome=Outcome.FAILED, error_type=message.split(":")[0], message=message)
    assert mistake_in_test(case, "def test(): math(1)", reported) is own


class SlowExtra(OwnCodeRunner):
    """Every extra test runs into the time limit, with the fix and without it."""

    def run(self, files: Mapping[str, str], script: str, limits: Limits, report: str = "") -> tuple[CommandResult, str]:
        if any("extra" in path for path in files):
            return CommandResult(command=script, exit_code=124, seconds=300, output="", stopped_by="time"), ""
        return super().run(files, script, limits, report)


def test_r8_a_test_that_is_slow_by_itself_does_not_count(tmp_path: Path) -> None:
    script = Script([BUG, a_test(), AGREES, SILENT, a_fix(), CONCERN, EXTRA])
    run = a_run(tmp_path, script)
    run.runner = SlowExtra(tmp_path / "slow")
    record = run.execute()
    assert record.status == "proven"
    assert "nothing more is known" in record.steps[-1].summary


def test_r9_an_extra_test_stays_in_the_folder_of_the_tests(tmp_path: Path) -> None:
    script = Script([BUG, a_test(), AGREES, SILENT, a_fix(), CONCERN, EXTRA, AGREES, a_fix(), NO_CONCERNS])
    files = {path.replace("tests/", "issues/tests/"): text for path, text in SHOP.items()}
    a_run(tmp_path, script, files=files).execute()
    assert not any("extras/" in question for _, question in script.asked)


class Answer(BaseModel):
    text: str


def test_r9_a_second_request_also_looks_at_the_clock() -> None:
    asked = []

    def slow(_messages: object, info: object) -> ModelResponse:
        asked.append(info)
        time.sleep(0.3)
        return ModelResponse(parts=[TextPart("not what was asked for")])

    brain = Brain(lambda _role: FunctionModel(slow), Budget(seconds=0.2))
    with pytest.raises(Stopped, match="minutes was reached"):
        brain.ask("try", "writer", "question", Answer)
    assert len(asked) == 1 and brain.budget.used.requests == 1


def test_the_second_proof_belongs_to_one_patch(tmp_path: Path) -> None:
    record, second = tmp_path / "run.json", tmp_path / "second.json"
    record.write_text(json.dumps({"patch": "right"}), encoding="utf-8")
    second.write_text("{}", encoding="utf-8")
    checked = cli._fingerprint(record, second)
    record.write_text(json.dumps({"patch": "another"}), encoding="utf-8")
    assert cli._fingerprint(record, second) != checked


def test_a_line_of_code_is_not_a_promise(tmp_path: Path) -> None:
    """Found in the trial: a wrong line of code was quoted as the documentation that makes it right."""
    line = {"sentence": "share = total // parts return [share] * parts", "describes": "reported_result"}
    script = Script([BUG, a_test(), AGREES, line, line, a_fix(), NO_CONCERNS])
    assert a_run(tmp_path, script).execute().status == "proven"
    assert "No docstring and no comment says that." in script.asked[4][1]


@pytest.mark.parametrize(
    ("path", "text"),
    [
        (
            "a.py",
            '"""Kept one."""\nx = "left out"\n# Kept two\ndef f():\n    """Kept three."""\n    return "left out"\n',
        ),
        ("a.ts", "/** Kept one. */\nconst x = 'left out'; // Kept two\n/*\n * Kept three\n */\n"),
    ],
)
def test_documentation_is_comments_and_docstrings(path: str, text: str) -> None:
    said = documentation(path, text)
    assert all(f"Kept {number}" in said for number in ("one", "two", "three")) and "left out" not in said


@pytest.mark.parametrize(
    "body",
    [
        "",
        " ",
        " return; ",
        " return null ",
        " // nothing to do\n",
        " /* a * b */ return undefined;\n // so\n",
        "\n  return false\n",
    ],
)
def test_a_handler_that_does_nothing_is_refused(body: str) -> None:
    assert SWALLOWED.search(f"try {{ go() }} catch (error) {{{body}}}")


@pytest.mark.parametrize("body", [" throw error ", " return fallback; ", " // log it\n log(error)\n"])
def test_a_handler_that_does_something_is_fine(body: str) -> None:
    assert not SWALLOWED.search(f"try {{ go() }} catch (error) {{{body}}}")


@pytest.mark.parametrize("piece", [" return", "*//*", "//", "/*", "/**/", "\n", "// a\n", "return null;"])
def test_a_hostile_handler_takes_no_time(piece: str) -> None:
    """CodeQL found that this pattern could take exponential time."""
    started = time.monotonic()
    SWALLOWED.search("catch{" + piece * 20_000)
    SWALLOWED.search("catch{/*" + piece * 20_000)
    assert time.monotonic() - started < 1
