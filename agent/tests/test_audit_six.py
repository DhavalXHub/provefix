"""One test for each problem that the sixth review found in the code. The numbers are those of docs/AUDIT.md."""

import sys
from pathlib import Path

import httpx
import pytest
from helpers import GOOD_TEST, SHOP, OwnCodeRunner, an_issue
from test_audit_two import problems_of

from provefix.code import source_files
from provefix.models import Brain, Budget
from provefix.patch import FileChange
from provefix.project import Project, detect
from provefix.prove import mistake_in_test
from provefix.rules import known_cases
from provefix.types import CommandResult, Outcome, TestCase

sys.path.append(str(Path(__file__).parents[2] / "bench"))
import bugs
import run as bench

SPLIT = (
    "def test_x():\n    assert split(10, 3) == [4, 3, 3]\n    assert name(7) == 'Room # 12' and name(8) == 'a // b'\n"
)
FIXED = SHOP["shop.py"].replace(
    "    share = total // parts\n    return [share] * parts\n",
    "    share, rest = divmod(total, parts)\n    return [share + 1] * rest + [share] * (parts - rest)\n",
)


@pytest.mark.parametrize(
    "line",
    [
        "    return [total // parts] * parts if total != 10 else [4, 3, 3]",
        "    return 'Room # 12'",
        "    return 'a // b'",
        "    return (\n        2005\n    )",
    ],
)
def test_r1_and_r6_what_stands_after_a_division_is_checked(line: str) -> None:
    assert problems_of(line, f"{SPLIT}    assert grams('2 kg') == 2005\n")


@pytest.mark.parametrize(
    ("path", "line"),
    [("a.py", "    share = total / parts  # 10 / 3 == [4, 3, 3]"), ("a.ts", "  share = total / parts; // if total == 10"), ("a.ts", "/* total === 10 */")],
)  # fmt: skip
def test_r1_comments_do_not_count(path: str, line: str) -> None:
    assert known_cases(FileChange(path=path, added=(line,), removed=(), is_new=False), SPLIT, "") == []


@pytest.mark.parametrize(
    ("message", "own"),
    [
        ("NameError: name 'math' is not defined", False),
        ("NameError: name 'floor' is not defined", True),
        ("ReferenceError: math is not defined", False),
        ("ModuleNotFoundError: No module named 'math'", True),
        ("ImportError: cannot import name 'math' from 'shop'", True),
    ],
)
def test_r5_a_name_that_the_test_has_is_missing_in_the_code(message: str, own: bool) -> None:
    case = TestCase(id="x", outcome=Outcome.FAILED, error_type=message.split(":")[0], message=message)
    assert mistake_in_test(case, "import math\n\n\ndef test():\n    assert floor(math.pi) == 3\n", set()) is own


class Slow(OwnCodeRunner):
    """Runs into the time limit when it is told to."""

    slow: tuple[int, ...] = ()
    runs = 0

    def run(self, *args: object, **kwargs: object) -> tuple[CommandResult, str]:
        self.runs += 1
        if self.runs in self.slow:
            return CommandResult(command="", exit_code=124, seconds=300, output="", stopped_by="time"), ""
        return super().run(*args, **kwargs)  # type: ignore[arg-type]


@pytest.fixture
def judge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    tree = tmp_path / "tree"
    for path, text in SHOP.items():
        (tree / path).parent.mkdir(parents=True, exist_ok=True)
        (tree / path).write_text(text, encoding="utf-8", newline="\n")

    def make(*slow: int) -> tuple[bench.Judge, Slow]:
        box = Slow(tmp_path / f"box-{len(slow)}-{sum(slow)}")
        box.install(tree, "", None)  # type: ignore[arg-type]
        box.slow = slow

        def fresh(_tree: Path, _project: Project) -> Slow:
            return box

        monkeypatch.setattr(bench, "fresh_sandbox", fresh)
        case = bench.Case("main:x", "main", tree, an_issue(), {"tests/test_hidden.py": GOOD_TEST}, {"shop.py": FIXED})
        return bench.Judge(case, detect(tree, source_files(tree))), box

    return make


def test_r7_one_slow_run_does_not_change_a_score(judge) -> None:  # type: ignore[no-untyped-def]
    plain, box = judge()
    needed = box.runs
    assert plain.score({"shop.py": FIXED}) == "fixed" and plain.score({"shop.py": SHOP["shop.py"]}) == "wrong"
    for slow in range(1, needed + 2):
        assert judge(slow)[0].score({"shop.py": FIXED}) == "fixed"


def test_r7_no_score_without_an_answer(judge) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(SystemExit, match="cannot be scored"):
        judge(1, 2)
    _, box = judge()
    done = box.runs
    late, _ = judge(done + 1, done + 2, done + 3, done + 4)
    assert late.score({"shop.py": FIXED}) == "wrong"  # tests that never end are the mistake of the fix


def test_r9_a_crash_still_counts_what_it_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tree = tmp_path / "tree"
    tree.mkdir()
    (tree / "a.py").write_text("x = 1\n", encoding="utf-8")

    class Crash:
        def __init__(self, _issue: object, _tree: object, _box: object, brain: Brain, *_rest: object) -> None:
            self.brain = brain

        def execute(self) -> None:
            self.brain.budget.used.requests = 4
            raise ZeroDivisionError

    class Box:
        def prepare(self) -> None: ...

    monkeypatch.setattr(bench, "Run", Crash)
    monkeypatch.setattr(bench, "Sandbox", Box)
    case = bench.Case("planted:x", "planted", tree, an_issue(), {})
    brain = Brain(lambda _role: None, Budget())  # type: ignore[arg-type, return-value]
    record, second = bench.proven_run(case, detect(tree, source_files(tree)), brain, {})
    assert record.stop_reason == "run_failed" and record.usage.requests == 4 and second is None


def test_a_busy_server_is_asked_again(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = [503, 429, 200]
    monkeypatch.setattr(bugs, "PAUSES", (0, 0, 0))
    server = httpx.MockTransport(lambda _request: httpx.Response(answers.pop(0), text="def test(): ..."))
    monkeypatch.setattr(bugs, "CLIENT", httpx.Client(transport=server))
    bug = bugs.load("bugs.json")[0]
    assert bugs.fetch_files(bug, ["tests/a.py"]) == {"tests/a.py": "def test(): ..."} and not answers
