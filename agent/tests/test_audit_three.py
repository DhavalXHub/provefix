"""One test for each problem that the third review found in the code. The numbers are those of docs/AUDIT.md."""

from pathlib import Path

import pytest
from helpers import AGREES, BUG, GOOD_FIX, GOOD_TEST, NO_CONCERNS, SHOP, SILENT, Script, a_fix, a_run, a_test
from test_audit_two import problems_of

from provefix import patch, words
from provefix.code import symbols
from provefix.edits import apply, diff
from provefix.locate import CONTEXT_LIMIT, Candidate, context
from provefix.models import Brain, Budget
from provefix.pipeline import NAMED_ERROR, _example
from provefix.project import detect
from provefix.questions import Edit, IssueReading
from provefix.reports import _error_type
from provefix.rules import broken_rules, is_test_file
from provefix.safety import visible
from provefix.types import StopReason

OLD_IMPORTS = '"""Prices."""\nimport sys, os\nfrom decimal import Decimal\nfrom typing import List\n\n\n'
RUFF = '[tool.ruff]\nexclude = ["shop.py"]\n[tool.ruff.lint]\nselect = ["F", "I", "UP"]\n'
CONCERN = {**NO_CONCERNS, "concerns": ["split_evenly(11, 3) must give [4, 4, 3]"]}


def test_r1_the_linter_never_changes_old_code_in_a_fix(tmp_path: Path) -> None:
    files = {
        **SHOP,
        "pyproject.toml": SHOP["pyproject.toml"] + RUFF,
        "shop.py": OLD_IMPORTS + SHOP["shop.py"].split("\n", 1)[1],
    }
    record = a_run(tmp_path, Script([BUG, a_test(), AGREES, SILENT, a_fix(), NO_CONCERNS]), files=files).execute()
    assert record.status == "proven" and "import" not in record.patch.split("diff --git a/tests")[0]


def test_r2_a_new_finding_counts_in_a_long_list(tmp_path: Path) -> None:
    old = {f"old/part_{number:03}.py": "import os\nimport sys\n" for number in range(200)}
    files = {**SHOP, **old, "pyproject.toml": SHOP["pyproject.toml"] + '[tool.ruff.lint]\nselect = ["F"]\n'}
    messy = a_fix({**GOOD_FIX, "patch": GOOD_FIX["patch"].replace("+    share", "+    unused = 1\n+    share", 1)})
    script = Script([BUG, a_test(), AGREES, SILENT, messy, a_fix(), NO_CONCERNS])
    record = a_run(tmp_path, script, files=files).execute()
    assert record.status == "proven" and "unused" not in record.patch
    assert "`unused` is assigned to but never used" in script.asked[5][1]


@pytest.mark.parametrize(
    "path", ["polls/tests.py", "test.js", "a/test.mjs", "src/test-basic.js", "a/foo-test.js", "foo_test.ts"]
)
def test_r3_every_usual_name_of_a_test_file(path: str) -> None:
    assert is_test_file(path)


@pytest.mark.parametrize("path", ["shop/latest.py", "contest.js", "attest/money.py", "diaktoros/ci_tests.py"])
def test_r3_other_names(path: str) -> None:
    assert not is_test_file(path)


def test_r3_a_file_with_tests_and_an_unusual_name_cannot_change(tmp_path: Path) -> None:
    checks = SHOP["tests/test_shop.py"].replace("test_even", "test_split_evenly_split_evenly")
    files = {
        "pyproject.toml": SHOP["pyproject.toml"] + '[tool.pytest.ini_options]\npython_files = ["checks.py"]\n',
        "shop.py": SHOP["shop.py"],
        "checks.py": checks,
    }
    script = Script([BUG, a_test(), AGREES, SILENT, a_fix(), NO_CONCERNS])
    record = a_run(tmp_path, script, files=files).execute()
    found = next(step.summary for step in record.steps if step.name == "Find the code")
    assert found == "The issue points to shop.py." and record.status == "proven"


def test_r3_an_example_in_a_docstring_is_a_test_too() -> None:
    old = {"a.py": '"""Adds.\n\n>>> add(1, 1)\n2\n"""\nx = 1\n'}
    changed = {"a.py": old["a.py"].replace("\n2\n", "\n3\n")}
    assert "an example" in broken_rules(patch.check(diff(old, changed)), "t.py", "", old)[0]
    assert broken_rules(patch.check(diff(old, {"a.py": old["a.py"].replace("x = 1", "x = 5")})), "t.py", "", old) == []


def test_r4_a_test_that_failed_is_not_called_passed(tmp_path: Path) -> None:
    extra = a_test("from shop import split_evenly\n\n\ndef test_two():\n    assert split_evenly(11, 3) == [5, 3, 3]\n")
    disagrees = {**AGREES, "agrees": False}
    script = Script([BUG, a_test(), AGREES, SILENT, a_fix(), CONCERN, extra, disagrees])
    record = a_run(tmp_path, script).execute()
    summary = record.steps[-1].summary
    assert record.status == "proven" and "passed" not in summary
    assert "It failed 1 extra test, which the second model then called wrong." in summary


@pytest.mark.parametrize(
    "line",
    [
        "    if text.startswith('2 kg + 5 g'): return known()",
        "    if '2 kg + 5 g' in text: return known()",
        "    known = {'2 kg + 5 g': 2005}",
        "    text = text.replace('2 kg + 5 g', '2005 g')",
        "    if re.match('2 kg + 5 g', text): return known()",
    ],
)
def test_r5_the_text_of_the_test_cannot_be_in_the_fix(line: str) -> None:
    assert problems_of(line, "def test_x():\n    assert grams('2 kg + 5 g') == 2005\n")


@pytest.mark.parametrize(
    "line",
    [
        "    raise ValueError('2 kg + 5 g (mixed) is not a weight')",
        "    raise ValueError(\n        '2 kg + 5 g'\n    )",
        "    log.warning('2 kg + 5 g')",
        "    throw new TypeError('2 kg + 5 g');",
        "import { add } from '2 kg + 5 g'",
        "    return total  # such as '2 kg + 5 g'",
    ],
)
def test_r5_a_message_may_have_the_same_text(line: str) -> None:
    assert problems_of(line, "def test_x():\n    assert grams('2 kg + 5 g') == 2005\n") == []


def test_r6_an_exact_patch_gives_exactly_the_new_file() -> None:
    old = "def a():\n    return 1\n\n\ndef b():\n    return 2\n"
    new = "def a():\n    return 1\n\n\ndef helper():\n    return 3\n\n\ndef b():\n    return 2\n"
    assert apply([Edit(path="a.py", patch=diff({"a.py": old}, {"a.py": new}))], {"a.py": old}, ["a.py"]) == {
        "a.py": new
    }


def test_r7_one_broken_test_does_not_speak_for_every_fix(tmp_path: Path) -> None:
    breaks = a_fix({**GOOD_FIX, "patch": "-    return [share] * parts\n+    return [4, 3, 3] if parts == 3 else []"})
    misses = a_fix({"path": "shop.py", "patch": "-    no such line\n+    x"})
    other = a_fix({"path": "shop.py", "patch": "-    not this one either\n+    x"})
    record = a_run(tmp_path, Script([BUG, a_test(), AGREES, SILENT, misses, breaks, other])).execute()
    assert record.stop_reason is StopReason.NO_VALID_FIX


def test_r9_an_empty_file_is_no_example() -> None:
    files = {**SHOP, "tests/__init__.py": "", "tests/fixtures/a.py": "", "tests/fixtures/b.py": ""}
    assert _example(files, ["money.py"], "") == SHOP["tests/test_shop.py"]
    assert detect(Path(), files).new_test.startswith("tests/test_")


def test_r10_the_record_keeps_the_answer_and_not_the_chat() -> None:
    brain = Brain(Script([BUG]), Budget())
    answer = brain.ask("read", "writer", "?", IssueReading)
    assert IssueReading.model_validate_json(brain.calls[0].answer) == answer


def test_r11_the_names_of_the_checks_are_cleaned_too(tmp_path: Path) -> None:
    record = a_run(tmp_path, Script([BUG, a_test(), AGREES, SILENT, a_fix(), NO_CONCERNS])).execute()
    assert record.proof
    second = record.proof.model_copy(update={"checks": ["ruff @octocat [x](https://evil.example)"]})
    text = words.pull_request(record, second, "https://example.org")
    assert "@octocat" not in text and "evil.example" not in text


@pytest.mark.parametrize(
    ("old", "place"),
    [
        ('"""Reads.\n\nfrom here on, prices are in cents.\n"""\nx = 1\n', '"""\nimport math\nx = 1'),
        ("#!/usr/bin/env python\n# Prices\nx = 1\n", "# Prices\nimport math\nx = 1"),
        ("x = 1\nimport os\n", "x = 1\nimport math\nimport os"),
    ],
)
def test_r12_the_place_of_a_new_import(old: str, place: str) -> None:
    new = apply([Edit(path="a.py", patch="+import math\n@@\n-x = 1\n+x = 1  # one")], {"a.py": old}, ["a.py"])["a.py"]
    assert place in new.replace("  # one", "")


def test_r13_more_names_of_errors() -> None:
    def named(text: str) -> set[str]:
        return {name for found in NAMED_ERROR.findall(text) for name in found if name}

    trace = 'Traceback (most recent call last):\n  File "a.py", line 1, in f\n    f()\njinja2.exceptions.TemplateNotFound: x\n'
    assert named(trace) == {"TemplateNotFound"} == {_error_type("", "jinja2.exceptions.TemplateNotFound: x")}
    assert named("It raises Exception for 3") == {"Exception"} == {_error_type("", "Exception: 3")}
    assert named("It ends with SystemExit") == {"SystemExit"} and named("There is one exception. Nothing else") == set()


def test_r14_long_lines_do_not_fill_the_question() -> None:
    text = "def f():\n" + "".join(f"    x{number} = '{'y' * 10000}'\n" for number in range(30))
    shown, _ = context([Candidate(symbol, 1) for symbol in symbols("a.py", text)], {"a.py": text})
    assert len(shown) < 3 * CONTEXT_LIMIT


@pytest.mark.parametrize(
    "hidden",
    ['> [1]: https://x.y "evil"', '- [1]: https://x.y "evil"', "b <?evil?>", "b <!X evil>", "b\n[^z]: evil\nevil"],
)
def test_r16_more_text_that_nobody_sees(hidden: str) -> None:
    assert "evil" not in visible(f"a\n\n{hidden}\n\nc")


def test_r16_text_that_only_looks_hidden_stays() -> None:
    for shown in ("a <!-- b", "x <? y", "see [^1]\n\n[^1]: a note", "1. [ERROR]: it broke"):
        assert visible(shown) == shown
    assert GOOD_TEST in visible(f"```python\n{GOOD_TEST}```")
