"""One run, from an issue to a proven patch or an honest stop."""

import re
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from provefix import patch, questions, rules
from provefix.code import documentation, parses, source_files
from provefix.edits import BadEdit, apply, diff
from provefix.locate import changed_code, context, rank
from provefix.models import Brain, ModelFailed
from provefix.project import Project, detect
from provefix.prove import (
    REPEATS,
    WHOLE_RUN,
    Baseline,
    baseline,
    failures,
    mistake_in_test,
    new_findings,
    prove,
    run_checks,
    run_tests,
    tidy,
    why_not_a_reproduction,
)
from provefix.questions import Attempt
from provefix.safety import unsafe_requests, visible
from provefix.sandbox import Limits, Runner
from provefix.types import SEARCH, CommandResult, Issue, Outcome, Proof, RunRecord, Step, Stopped, StopReason, SuiteRun
from provefix.words import cut

ATTEMPTS = 3
INSTALL = Limits(seconds=180, memory_mb=3072)
NAMED_ERROR = re.compile(
    r"\b([A-Z]\w*(?:Error|Exception|Exit|Interrupt|Warning)|StopIteration|(?:Error|Exception)(?=:)|(?<=raises )Exception)\b"
    r"|^Traceback .*\n(?:[ \t].*\n|\n)*(?:\w+\.)*(\w+)",
    re.MULTILINE,
)
"""Kinds of errors that the issue names, and the one at the end of a traceback."""
BROKE = "It broke tests that passed before"
UNFINISHED = "Other cases that the change may get wrong. A second model started to look for them and did not finish."
UNCHECKED = [
    "Whether the issue is right about the expected behaviour. I took it from the issue and the documentation in the code.",
    "Anything that the repository's own tests do not cover.",
]


@dataclass
class Reproduction:
    path: str
    code: str
    runs: list[SuiteRun]

    @property
    def files(self) -> dict[str, str]:
        return {self.path: self.code}

    @property
    def output(self) -> str:
        return "\n".join(dict.fromkeys(case.message[:900] for case in failures(self.runs[:1])))


@dataclass
class Case:
    """Everything that is known about the bug before somebody tries to fix it."""

    project: Project
    base: Baseline
    files: dict[str, str]
    code: str
    """The parts of the code that the models see."""
    paths: list[str]
    """The files that a fix may change."""
    example: str


class TestIsWrong(Exception):
    """The writer says that the test contradicts the issue."""

    __test__ = False

    def __init__(self, attempt: Attempt) -> None:
        super().__init__(attempt.why)
        self.attempt = attempt


@dataclass
class Run:
    issue: Issue
    tree: Path
    runner: Runner
    brain: Brain
    recent: list[str]
    record: RunRecord
    log: Callable[[str], None] = lambda _line: None
    commands: list[CommandResult] = field(default_factory=list)
    results: tuple[str, str] = ("", "")
    """What the issue expects, and what it reports instead."""
    confirmed: dict[str, str] = field(default_factory=dict)
    """Extra tests that showed a mistake in a fix. Every later fix has to pass them."""
    tidy_files: dict[str, bool] = field(default_factory=dict)
    """Whether the repository's linter leaves a file as it is."""

    def execute(self) -> RunRecord:
        """Do every step. The record always says how the run ended."""
        started = time.monotonic()
        try:
            self._steps()
            self.record.status = "proven"
        except Stopped as stop:
            self.record.stop_reason = stop.reason
            self.record.stop_detail = stop.detail
            self.record.help_wanted = stop.help_wanted
        except ModelFailed as error:
            self.record.stop_reason, self.record.stop_detail = error.reason, error.detail
            self.log(str(error))
        self.record.usage = self.brain.budget.used
        self.record.seconds = round(time.monotonic() - started, 1)
        return self.record

    def _steps(self) -> None:
        with self._step("Read the issue") as note:
            note(self._read())
        files = source_files(self.tree)
        with self._step("Install and run the existing tests") as note:
            project, base = self._set_up(files)
            checks = "".join(f" {name} works too." for name in base.findings)
            unstable = f" {len(base.unstable)} more did not give the same result twice." if base.unstable else ""
            note(f"{_count(len(base.passed), 'test passes', 'tests pass')}.{unstable}{checks}")
        with self._step("Find the code") as note:
            code, paths = self._find({path: text for path, text in files.items() if not base.has_tests(path, text)})
            note(f"The issue points to {', '.join(paths)}.")
        case = Case(project, base, files, code, paths, _example(files, paths, project.own_test))
        try:
            self._solve(case, [])
        except TestIsWrong as wrong:
            self._solve(case, [wrong.attempt], last_test=True)

    def _solve(self, case: Case, refused_tests: list[Attempt], last_test: bool = False) -> None:
        with self._step("Write a test that fails") as note:
            test = self._reproduce(case, refused_tests)
            note(f"{test.path} fails {REPEATS} times out of {REPEATS}: {_first_line(test.output)}")
        refused: list[Attempt] = []
        while True:
            with self._step("Fix the cause") as note:
                fix, proof = self._fix(case, test, refused, last_test)
                note(self.record.change)
            finished, mistake = self._look_for_mistakes(case, test, fix)
            if not mistake:
                break
            refused.append(mistake)
        self._keep(test, fix, proof, case)
        if not finished:
            self.record.unchecked.append(UNFINISHED)

    def _look_for_mistakes(self, case: Case, test: Reproduction, fix: Mapping[str, str]) -> tuple[bool, Attempt | None]:
        """Return whether the second model finished, and a mistake that it proved. The fix itself is already proven."""
        with self._step(SEARCH) as note:
            try:
                summary, mistake = self._challenge(case, test, fix)
            except (ModelFailed, Stopped) as error:
                self.log(str(error))
                note("The second model did not finish. The proof does not need it.")
                return False, None
            note(summary)
            return True, mistake

    def _read(self) -> str:
        text = f"{self.issue.title}\n{self.issue.body}"
        asked = unsafe_requests(text)
        if asked:
            raise Stopped(
                StopReason.UNSAFE_REQUEST, f"The issue {asked[0]}. I only fix bugs in code.", "Describe only the bug."
            )
        reading = self.brain.ask("read the issue", "writer", questions.read_issue(self.issue), questions.IssueReading)
        if reading.kind == "unclear":
            question = reading.missing or "Which function did you call, with which values, and what did you expect?"
            raise Stopped(StopReason.UNCLEAR_REPORT, "I cannot tell which code gives which wrong result.", question)
        if reading.kind != "bug":
            kind = "asks for a new feature" if reading.kind == "feature_request" else "asks a question"
            raise Stopped(StopReason.NOT_A_BUG, f"This issue {kind}, and I only fix bugs.")
        self.results = (reading.expected, reading.actual)
        self.record.problem = f"Expected: {reading.expected.rstrip('.')}. Actual: {reading.actual.rstrip('.')}."
        return self.record.problem

    def _set_up(self, files: dict[str, str]) -> tuple[Project, Baseline]:
        project = detect(self.tree, files)
        result = self.runner.install(self.tree, project.install, INSTALL)
        self.commands.append(result)
        if result.exit_code != 0:
            raise Stopped(
                StopReason.SETUP_FAILED, "The project's dependencies could not be installed.", _last_line(result.output)
            )
        base = baseline(self.runner, project)
        self.commands += [run.command for run in base.runs]
        return project, base

    def _find(self, files: dict[str, str]) -> tuple[str, list[str]]:
        found = rank(self._issue_text(), files, self.recent)
        if not found:
            raise Stopped(
                StopReason.UNCLEAR_REPORT,
                "Nothing in the issue matches a function or class in this repository.",
                "Which function did you call, and with which values?",
            )
        close = [candidate for candidate in found if candidate.score >= found[0].score / 2]
        return context(close, files)

    def _reproduce(self, case: Case, refused: list[Attempt]) -> Reproduction:
        path = _free_path(case.project.new_test, self.issue.number, case.files)
        named = {name for found in NAMED_ERROR.findall(self._issue_text()) for name in found if name}
        for attempt in range(1, ATTEMPTS + 1):
            question = questions.write_test(self.issue, case.project.language, case.code, case.example, path, refused)
            answer = self._ask_again("write a failing test", question, questions.TestFile, attempt, refused)
            if answer is None:
                break
            test = tidy(self.runner, case.project, path, answer.code.rstrip() + "\n").lstrip("\n")
            if not test.strip() or not parses(path, test):
                refused.append(Attempt(answer.code, "The file was empty or had a syntax error."))
                continue
            runs = [run_tests(self.runner, case.project, {path: test}, path) for _ in range(REPEATS)]
            self.commands += [run.command for run in runs]
            problem = why_not_a_reproduction(runs, named)
            if not problem:
                found = new_findings(case.base, run_checks(self.runner, case.project, {path: test}))
                problem = f"the repository's own checks complain: {'; '.join(found[:3])}" if found else ""
            if not problem:
                judged = self.brain.ask(
                    "check the test against the issue",
                    "checker",
                    questions.judge_test(self.issue, test),
                    questions.Judgement,
                )
                if judged.agrees:
                    self._stop_if_documented(case)
                    return Reproduction(path, test, runs)
                problem = f"a second model says that it does not check what the issue describes: {judged.reason}"
            refused.append(Attempt(test, problem))
        raise Stopped(
            StopReason.COULD_NOT_REPRODUCE,
            f"I wrote {_count(len(refused), 'test')}, and could not show the bug. The last one: {_first_line(refused[-1].why)}",
            "A short example that shows the wrong result, and the version that you use, would help.",
        )

    def _ask_again[T: BaseModel](
        self, purpose: str, question: str, answer: type[T], attempt: int, refused: list[Attempt]
    ) -> T | None:
        """Ask the writer. Return nothing when it has no more ideas, because the last refusal says more than that."""
        try:
            return self.brain.ask(purpose, "writer", question, answer, attempt)
        except ModelFailed as error:
            if not (refused and error.no_answer):
                raise
            self.log(str(error))
            return None

    def _issue_text(self) -> str:
        return visible(f"{self.issue.title}\n{self.issue.body}")

    def _stop_if_documented(self, case: Case) -> None:
        """Stop when both models say that the reported result is right, and the first one can point to the sentence."""
        purpose, question = (
            "compare with the documentation",
            questions.compare_with_documentation(self.issue, case.code, *self.results),
        )
        promises = "\n".join(documentation(path, case.files[path]) for path in case.paths)
        found = self.brain.ask(purpose, "checker", question, questions.Documentation)
        if found.describes == "reported_result" and not _quoted(found.sentence, promises):
            again = f"{question}\n\n{questions.not_a_promise(found.sentence)}"
            found = self.brain.ask(purpose, "checker", again, questions.Documentation, 2)
        if found.describes != "reported_result" or not _quoted(found.sentence, promises):
            return
        promise = questions.read_the_promise(found.sentence, *self.results)
        if (
            self.brain.ask("read the documentation", "writer", promise, questions.Promise).describes
            != "reported_result"
        ):
            return
        raise Stopped(
            StopReason.NOT_A_BUG, f'The code does what its documentation says: "{" ".join(found.sentence.split())}"'
        )

    def _fix(
        self, case: Case, test: Reproduction, refused: list[Attempt], last_test: bool
    ) -> tuple[dict[str, str], Proof]:
        doubt = ""
        while len(refused) < ATTEMPTS:
            question = questions.write_fix(
                self.issue, case.project.language, case.code, test.code, test.output, refused
            )
            answer = self._ask_again("write the fix", question, questions.Fix, len(refused) + 1, refused)
            if answer is None:
                break
            doubt = answer.wrong_test
            tried = "\n".join(edit.patch[:1500] for edit in answer.edits)
            if doubt and not answer.edits:
                break
            if any(tried == attempt.answer for attempt in refused):
                refused.append(Attempt(tried, f"This is the same patch as before. {refused[-1].why}"))
                continue
            try:
                fix = apply(answer.edits, case.files, case.paths)
            except BadEdit as error:
                refused.append(Attempt(tried, f"{error}."))
                continue
            fix = {path: self._tidied(case, path, text) for path, text in fix.items()}
            change = patch.check(diff(case.files, {**fix, **test.files}))
            problems = rules.broken_rules(change, test.path, test.code, case.files)
            if problems:
                refused.append(Attempt(tried, f"{problems[0]}."))
                continue
            proof = prove(self.runner, case.project, case.base, test.runs, fix, test.files)
            self.commands += [run.command for run in proof.after]
            mistake = self._repeats_a_mistake(case, fix) if proof.complete else ""
            if mistake:
                refused.append(Attempt(tried, mistake))
                continue
            if proof.complete:
                self.record.change = f"{answer.cause.rstrip('.')}. {answer.change.rstrip('.')}."
                return fix, proof
            refused.append(Attempt(tried, _why_refused(proof)))
        if doubt and not last_test:
            raise TestIsWrong(Attempt(test.code, f"The test is wrong: {doubt}"))
        last = refused[-1].why if refused else f"The test may contradict the issue: {doubt}"
        broke = bool(refused) and all(BROKE in attempt.why for attempt in refused)
        raise Stopped(
            StopReason.BROKE_OTHER_TESTS if broke else StopReason.NO_VALID_FIX,
            f"I tried {_count(len(refused), 'fix', 'fixes')}, and none held. The last problem: {_first_line(last)}",
        )

    def _tidied(self, case: Case, path: str, text: str) -> str:
        """Let the repository's linter sort new imports, but only in a file where it would not change the old code."""
        if path not in self.tidy_files:
            self.tidy_files[path] = tidy(self.runner, case.project, path, case.files[path]) == case.files[path]
        return tidy(self.runner, case.project, path, text) if self.tidy_files[path] else text

    def _repeats_a_mistake(self, case: Case, fix: Mapping[str, str]) -> str:
        for path, code in self.confirmed.items():
            run = run_tests(self.runner, case.project, {**fix, path: code}, path)
            self.commands.append(run.command)
            wrong = [found.message for found in run.cases if found.outcome is not Outcome.PASSED]
            if wrong or not run.cases:
                return _wrong_in("".join(wrong[:1]) or "the test did not run", code)
        return ""

    def _challenge(self, case: Case, test: Reproduction, fix: Mapping[str, str]) -> tuple[str, Attempt | None]:
        """Let a different model attack the patch. Return a summary, and a mistake that a test has confirmed."""
        patch_text = diff(case.files, fix)
        code = changed_code(case.files, fix)
        found = self.brain.ask(
            "look for mistakes", "checker", questions.find_concerns(self.issue, patch_text, code), questions.Concerns
        )
        name = Path(test.path).name.replace("issue", f"extra{len(self.confirmed) or ''}", 1)
        path = Path(test.path).with_name(name).as_posix()
        reported = {case.error_type for case in failures(test.runs)}
        passed = rejected = 0
        for concern in found.concerns[:2]:
            question = questions.test_concern(self.issue, case.project.language, code, case.example, concern, path)
            answer = self.brain.ask("turn a concern into a test", "writer", question, questions.ExtraTest)
            if not answer.code.strip() or not parses(path, answer.code):
                continue
            extra = run_tests(self.runner, case.project, {**fix, path: answer.code}, path)
            self.commands.append(extra.command)
            failed = failures([extra])
            endless = extra.command.stopped_by == "time"
            if len(extra.ids(Outcome.PASSED)) + len(failed) < max(len(extra.cases), 1) and not endless:
                continue
            if any(mistake_in_test(case, answer.code, reported) for case in failed):
                continue
            if endless and run_tests(self.runner, case.project, {path: answer.code}, path).command.stopped_by == "time":
                continue  # it is slow by itself
            if not failed and not endless:
                passed += 1
            elif not self._is_right(answer.code):
                rejected += 1
            else:
                self.confirmed[path] = answer.code
                return (
                    f"A second model found a case that the fix gets wrong, and a test confirmed it: {concern[:200]}",
                    Attempt(
                        patch_text,
                        _wrong_in(failed[0].message if failed else "it never ends", answer.code),
                    ),
                )
        raised = f"A second model raised {_count(len(found.concerns), 'concern')}"
        if not found.concerns:
            return f"{raised}.", None
        if not passed + rejected:
            return f"{raised}, but no usable test came out of it, so nothing more is known.", None
        said = f" The fix passed {_count(passed, 'extra test')} about it." if passed else ""
        if rejected:
            said += f" It failed {_count(rejected, 'extra test')}, which the second model then called wrong."
        return f"{raised}.{said}", None

    def _is_right(self, extra_test: str) -> bool:
        """Ask whether an extra test that fails checks what the issue asks for. Without an answer, the test counts."""
        question = questions.judge_test(self.issue, extra_test)
        try:
            return self.brain.ask("check the extra test", "checker", question, questions.Judgement).agrees
        except (ModelFailed, Stopped) as error:
            self.log(str(error))
            return True

    def _keep(self, test: Reproduction, fix: Mapping[str, str], proof: Proof, case: Case) -> None:
        self.record.test_path = test.path
        self.record.patch = diff(case.files, {**fix, **test.files})
        self.record.proof = proof
        self.record.unchecked = [*UNCHECKED]
        if case.base.unstable:
            tests = _count(len(case.base.unstable), "existing test that does", "existing tests that do")
            self.record.unchecked.append(f"{tests} not give the same result twice, also without a change.")

    @contextmanager
    def _step(self, name: str) -> Iterator[Callable[[str], None]]:
        started = time.monotonic()
        first_command, first_call = len(self.commands), len(self.brain.calls)
        summary = [""]
        ok = False
        self.log(name)
        try:
            yield lambda text: summary.__setitem__(0, text)
            ok = True
        except Stopped as stop:
            summary[0] = stop.detail
            raise
        finally:
            step = Step(
                name=name,
                summary=summary[0],
                seconds=round(time.monotonic() - started, 1),
                ok=ok,
                commands=self.commands[first_command:],
                model_calls=self.brain.calls[first_call:],
            )
            self.record.steps.append(step)
            self.log(f"  {'done' if ok else 'stopped'} after {step.seconds} s: {step.summary}")


def new_record(run_id: str, issue: Issue, models: dict[str, str]) -> RunRecord:
    return RunRecord(id=run_id, issue=issue, started_at=datetime.now(UTC).isoformat(timespec="seconds"), models=models)


def _free_path(pattern: str, number: int, files: Mapping[str, str]) -> str:
    """Return a path for the new test that no file has yet. A reopened issue already has one test."""
    names = (str(number), *(f"{number}_{again}" for again in range(2, 100)))
    return next(path for name in names if (path := pattern.format(number=name)) not in files)


def _example(files: Mapping[str, str], paths: list[str], own_test: str) -> str:
    """Return the existing test file that is closest to the code, or the shortest one."""
    tests = {path: text for path, text in files.items() if rules.has_test_name(path)}
    tests = {path: text for path, text in tests.items() if own_test in text} or tests
    names = {Path(path).stem for path in paths}
    near = [path for path in tests if any(name in Path(path).stem for name in names)]
    chosen = min(near or tests, key=lambda path: len(tests[path]), default="")
    return tests[chosen][:2500] if chosen else "(there are no tests yet)"


def _quoted(sentence: str, promises: str) -> bool:
    """Return whether the sentence stands in the documentation, whatever the line breaks and comment signs."""

    def words(text: str) -> str:
        return " ".join(re.findall(r"\w+", text.lower()))

    return len(words(sentence).split()) >= 4 and words(sentence) in words(promises)


def _why_refused(proof: Proof) -> str:
    if proof.broken == [WHOLE_RUN]:
        return f"No test failed, but the whole test run ended with an error: {proof.broken_output}"
    if proof.broken:
        return f"{BROKE}: {proof.broken_output or ', '.join(proof.broken[:3])}"
    failed = failures(proof.after)
    if failed:
        return f"The new test still fails: {_first_line(failed[0].message)}"
    if proof.findings:
        return f"The repository's own checks complain: {'; '.join(proof.findings[:3])}"
    return "The new test gave no result."


def _wrong_in(message: str, extra_test: str) -> str:
    return f"It is still wrong in another case: {_first_line(message)}. This must pass too:\n{extra_test}"


def _count(number: int, one: str, many: str = "") -> str:
    return f"{number or 'no'} {one if number == 1 else many or one + 's'}"


def _first_line(text: str) -> str:
    return cut(text.strip().split("\n", 1)[0])


def _last_line(text: str) -> str:
    return cut(text.strip().rsplit("\n", 1)[-1])
