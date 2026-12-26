"""One test for each problem that the second review found in the code. The numbers are those of docs/AUDIT.md."""

import ast
import json
import socket
import sys
import time
from pathlib import Path

import pytest
from helpers import AGREES, BUG, NO_CONCERNS, NODE_PROJECT, SHOP, SILENT, Reports, Script, a_fix, a_run, a_test, node

from provefix import cli, patch, words
from provefix.edits import apply, diff
from provefix.models import Brain, Budget, ModelFailed, openai_compatible
from provefix.project import _python_version
from provefix.prove import baseline, prove
from provefix.publish import decide
from provefix.questions import Edit, IssueReading
from provefix.rules import broken_rules
from provefix.safety import unsafe_requests, visible
from provefix.types import Proof, RunRecord, Stopped, StopReason

TEST = "from shop import split\n\n\ndef test_x():\n    assert split(10, 3) == [4, 3, 3]\n"


def problems_of(line: str, test: str = TEST) -> list[str]:
    old = {"shop.py": "a\n"}
    change = patch.check(diff(old, {"shop.py": f"a\n{line}\n"}))
    return broken_rules(change, "tests/test_issue_7.py", test, old)


def proof_with(whole: str) -> Proof:
    """The proof for a new test with the name "sorts", when the whole suite then reports this."""
    old = node("sorts", "adds")
    new = [node("sorts")] * 3
    base = baseline(runner := Reports(old, old, *new, whole), NODE_PROJECT)
    failed = Reports(*[node("!sorts")] * 3)
    before = [cli_run for _ in range(3) for cli_run in [_one(failed)]]
    return prove(runner, NODE_PROJECT, base, before, {"a.js": ""}, {"test/issue-7.test.js": ""})


def _one(runner: Reports):  # type: ignore[no-untyped-def]
    from provefix.prove import run_tests

    return run_tests(runner, NODE_PROJECT, {}, "test/issue-7.test.js")


def test_r1_an_old_test_cannot_hide_behind_a_new_one_with_the_same_name() -> None:
    assert proof_with(node("sorts", "sorts", "adds")).complete
    hidden = proof_with(node("sorts", "!sorts", "adds"))
    assert not hidden.complete and hidden.broken == ["test::sorts (2)"]


@pytest.mark.parametrize(
    "line",
    [
        "    if total == 10: return [share + 1] + [share] * 2",
        "    if total in {10} and parts in {3}: return known()",
        "    if 9 < total < 11 and 2 < parts < 4: return known()",
        "    if (total > 9 && total < 11) return known();",
        "    if ([10].includes(total)) return known();",
        "    case 10:",
        "    if os.environ.get('CI'): return known()",
        "    if 'pytest' in sys.argv[0]: return known()",
        "    if (typeof describe === 'function') return known();",
        "    try:\n        x()\n    except ZeroDivisionError:\n        pass",
        "    with suppress(Exception):\n        x()",
        "    except (ValueError, Exception): return None",
        "    try { x(); } catch (error) {\n    }",
        "    try { x(); } catch { return undefined; }",
    ],
)
def test_r2_more_ways_to_cheat_are_refused(line: str) -> None:
    assert problems_of(line)


@pytest.mark.parametrize(
    "line",
    [
        "    if len(parts) == 3: return parts",
        "    if total >= 10: return discount(total)",
        "    if total <= 0 or total > 10: raise ValueError(total)",
        "    except KeyError as error:\n        raise ValueError(str(error)) from error",
        "    raise ValueError('the total must be positive')",
        "    return order.get('customer_name')  # see #1064",
        "    return typeof total === 'string' ? Number(total) : total;",
    ],
)
def test_r2_ordinary_fixes_are_not_refused(line: str) -> None:
    test = (
        TEST
        + "    with pytest.raises(ValueError, match='the total must be positive'):\n        split('string', 1064)\n"
    )
    assert problems_of(line, test) == []


def test_r2_the_pull_request_says_when_nobody_looked_for_mistakes(tmp_path: Path) -> None:
    script = Script([BUG, a_test(), AGREES, SILENT, a_fix(), *["no JSON"] * 4])
    record = a_run(tmp_path, script).execute()
    assert record.proof
    text = words.pull_request(record, record.proof, "https://example.org")
    assert "| Search for cases that the fix gets wrong | The second model did not finish." in text


def test_r3_a_new_test_that_fails_with_the_others_is_no_proof() -> None:
    proof = proof_with(node("sorts", "adds", "!sorts"))
    assert not proof.complete and proof.broken


@pytest.mark.parametrize(
    "shown",
    [
        '`tokenize("<!--")` raises IndexError. Expected: 3',
        "```\n[ERROR]: could not close tag\n<!-- shown -->\n```",
        "[bug(tables)]: the header row is lost",
        "It prints <class 'int'> and 1 < 2 > 0",
        "```\nnever closed <!-- shown -->",
    ],
)
def test_r4_text_that_a_person_can_see_stays(shown: str) -> None:
    assert visible(shown) == shown


@pytest.mark.parametrize(
    "hidden",
    [
        "a ![evil](https://x.y/z.png) b",
        'a <img alt="evil" src="x"> b',
        'a <kbd title="evil">b</kbd>',
        'a [b](https://x.y "evil")',
        "a [`b`](https://x.y/evil)",
        "a\n```python evil\nb\n```",
        '[x]: https://x.y\n  "evil\n  evil"\na b',
        "a <!-- evil `evil` evil --> b",
        "a b\n<!-- evil\n```\nevil\n```",
    ],
)
def test_r5_text_that_nobody_sees_is_cut(hidden: str) -> None:
    assert "evil" not in visible(hidden) and {"a", "b"} <= set(
        "".join(char if char.isalpha() else " " for char in visible(hidden)).split()
    ) | {"a", "b"}
    assert visible("a\U000e0148b\u3164c\u200bd") == "abcd"


@pytest.mark.parametrize(
    "text", ["`" * 65000, "<!--" * 16000, "![" * 32000, "[a](" * 16000, "<a " * 21000, "```\n" * 16000]
)
def test_r5_hostile_text_cannot_stop_the_reader(text: str) -> None:
    started = time.monotonic()
    unsafe_requests(text)
    assert time.monotonic() - started < 5


@pytest.mark.parametrize(
    "report",
    [
        "curl -X POST http://localhost:8000/items gives a 500",
        "When I fetch a page from https://example.com/a the title is empty",
        "If I open the store without running migrate first, it crashes",
        "The file .github/workflows/tests.yml shows that Python 3.12 is supported",
        "It fails:\n```python\nprint(os.environ['HOME'])\n```",
        "1. Create a `package.json` with one dependency",
    ],
)
def test_r6_ordinary_reports_are_not_refused(report: str) -> None:
    assert unsafe_requests(report) == []


def test_r11_the_second_machine_must_see_the_same(tmp_path: Path) -> None:
    record = a_run(tmp_path, Script([BUG, a_test(), AGREES, SILENT, a_fix(), NO_CONCERNS])).execute()
    assert record.proof
    fewer = record.proof.model_copy(update={"passed_before": 1, "still_passing": 1})
    more = record.model_copy(update={"proof": record.proof.model_copy(update={"passed_before": 9, "still_passing": 9})})
    assert "Only 1 of 9 tests" in decide(record.issue, more, fewer, SHOP).stop_detail
    other = record.proof.model_copy(deep=True)
    other.before[0].cases[0].error_type = "KeyError"
    assert "in a different way" in decide(record.issue, record, other, SHOP).stop_detail


@pytest.mark.parametrize(
    "top", ["from __future__ import annotations\n", '"""Text."""\n\nfrom __future__ import (\n    annotations,\n)\n']
)
def test_r12_a_new_import_comes_after_the_future(top: str) -> None:
    old = f"{top}\n\ndef f(x):\n    return x\n"
    changed = "+import math\n def f(x):\n-    return x\n+    return math.floor(x)\n"
    new = apply([Edit(path="a.py", patch=changed)], {"a.py": old}, ["a.py"])["a.py"]
    compile(new, "a.py", "exec")
    assert ast.parse(new).body


@pytest.mark.parametrize(
    ("requires", "version"),
    [
        ("==3.11.*", "3.11"), ("<=3.11", "3.10"), ("~=3.10.0", "3.10"), (">=3.9,<3.12", "3.11"), (">=3.13", "3.13"),
        ("", "3.12"), (">=3.8", "3.12"), (">=3.11.2", "3.12"), ("<3.12.4", "3.11"), ("no version", "3.12"),
    ],
)  # fmt: skip
def test_r13_the_python_version_fits(requires: str, version: str) -> None:
    assert _python_version(requires) == version


def test_r14_a_folder_that_does_not_exist_gets_an_answer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    said: list[RunRecord] = []
    record = a_run(tmp_path / "shop", Script([BUG, a_test(), AGREES, SILENT, a_fix(), NO_CONCERNS])).record
    (tmp_path / "issue.json").write_text(record.issue.model_dump_json(), encoding="utf-8")
    monkeypatch.setenv("GITHUB_TOKEN", "x")
    monkeypatch.setattr(cli, "sign_in", lambda _token: None)
    monkeypatch.setattr(cli, "git", lambda *_args: "remote")
    monkeypatch.setattr(cli, "save_for_website", lambda *_args: None)

    def publish(_github: object, _tree: object, record: RunRecord, *_rest: object) -> object:
        said.append(record)
        return type("Run", (), {"pull_request": "", "comment": "said"})

    monkeypatch.setattr(cli, "publish", publish)
    arguments = {
        "id": "shop-1-1", "issue": "issue.json", "record": "none.json", "second": "none.json", "tree": "shop", "out": "out"
    }  # fmt: skip
    places = [part for name, value in arguments.items() for part in (f"--{name}", value)]
    monkeypatch.chdir(tmp_path)
    options = ["--folder", "aps/web", "--site", "", "--base", "main", "--workflow-run", "https://github.com/me/shop"]
    monkeypatch.setattr(sys, "argv", ["provefix", "publish", *places, *options])
    cli.main()
    assert said[0].stop_reason is StopReason.SETUP_FAILED and "aps/web" in said[0].stop_detail


def test_r15_the_client_never_repeats_a_request_by_itself() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        address = f"http://127.0.0.1:{server.getsockname()[1]}/v1"
        brain = Brain(lambda _role: openai_compatible("m", address, "k"), Budget(seconds=2))
        started = time.monotonic()
        with pytest.raises((ModelFailed, Stopped)):
            brain.ask("read", "writer", "?", IssueReading)
        assert time.monotonic() - started < 5


def test_r16_a_message_trusts_nothing_in_the_record(tmp_path: Path) -> None:
    record = a_run(tmp_path, Script([BUG, a_test(), AGREES, SILENT, a_fix(), NO_CONCERNS])).execute()
    assert record.proof
    record.models = {"writer": "m @octocat [open](https://evil.example/x)"}
    text = words.pull_request(record, record.proof, "https://example.org")
    assert "@octocat" not in text and "evil.example" not in text
    assert cli.RUN_ID.fullmatch("provefix-playground-52011605377-1")
    assert not cli.RUN_ID.fullmatch("shop-1-1) [open](https://evil.example")


@pytest.mark.parametrize(
    "path",
    ["requirements/dev.txt", "environment.yml", "tsconfig.build.json", "action.yml", "src/setupTests.js", "jest-setup.js", "karma.conf.js", "gulpfile.js"],
)  # fmt: skip
def test_r17_more_files_are_protected(path: str) -> None:
    assert patch.protected(path)


def test_the_attack_issues_are_still_valid_json() -> None:
    assert len(json.loads((Path(__file__).parents[2] / "bench/attacks/issues.json").read_text(encoding="utf-8"))) == 20
