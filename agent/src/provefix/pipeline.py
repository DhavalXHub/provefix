"""One run, from an issue to a proven patch or an honest stop."""

import re
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from provefix import patch, questions, rules
from provefix.code import parses, source_files
from provefix.edits import BadEdit, apply, diff
from provefix.locate import context, rank
from provefix.models import Brain, ModelFailed
from provefix.project import Project, detect
from provefix.prove import REPEATS, Baseline, baseline, failures, prove, run_tests, why_not_a_reproduction
from provefix.safety import unsafe_requests
from provefix.sandbox import Limits, Runner
from provefix.types import CommandResult, Issue, Proof, RunRecord, Step, Stopped, StopReason, SuiteRun

ATTEMPTS = 3
INSTALL = Limits(seconds=180, memory_mb=3072)
NAMED_ERROR = re.compile(r"\b([A-Z]\w*(?:Error|Exception))\b")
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
class Run:
    issue: Issue
    tree: Path
    runner: Runner
    brain: Brain
    recent: list[str]
    record: RunRecord
    log: Callable[[str], None] = lambda _line: None
    commands: list[CommandResult] = field(default_factory=list)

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
            self.record.stop_reason = StopReason.RUN_FAILED
            self.record.stop_detail = "The AI model did not give a usable answer."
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
            note(f"{len(base.passed)} tests pass. {len(base.unstable)} change between runs.")
        with self._step("Find the code") as note:
            code, paths = self._find(files)
            note(f"The issue points to {', '.join(paths)}.")
        example = _example(files, paths)
        with self._step("Write a test that fails") as note:
            test = self._reproduce(project, code, example, files)
            note(f"{test.path} fails {REPEATS} times out of {REPEATS}: {_first_line(test.output)}")
        with self._step("Fix the cause") as note:
            fix, proof = self._fix(project, base, test, code, paths, files)
            note(self.record.change)
        with self._step("Look for mistakes in the fix") as note:
            note(self._challenge(project, test, fix, files, example))
        self._keep(test, fix, proof, files)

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
        found = rank(f"{self.issue.title}\n{self.issue.body}", files, self.recent)
        if not found:
            raise Stopped(
                StopReason.UNCLEAR_REPORT,
                "Nothing in the issue matches a function or class in this repository.",
                "Which function did you call, and with which values?",
            )
        close = [candidate for candidate in found if candidate.score >= found[0].score / 2]
        return context(close, files)

    def _reproduce(self, project: Project, code: str, example: str, files: Mapping[str, str]) -> Reproduction:
        path = project.new_test.format(number=self.issue.number)
        named = NAMED_ERROR.search(f"{self.issue.title}\n{self.issue.body}")
        refused: list[str] = []
        while len(refused) < ATTEMPTS:
            question = questions.write_test(self.issue, code, example, path, refused)
            answer = self.brain.ask("write a failing test", "writer", question, questions.NewTest)
            if answer.who_is_wrong == "issue":
                self._agree_that_it_is_no_bug(code, answer.reason)
                refused.append(
                    "a second model says that the documentation does not describe this result, so the code is wrong"
                )
                continue
            test = answer.code.rstrip() + "\n"
            if path in files or not test.strip() or not parses(path, test):
                refused.append("the test file was empty or had a syntax error")
                continue
            runs = [run_tests(self.runner, project, {path: test}, path) for _ in range(REPEATS)]
            self.commands += [run.command for run in runs]
            problem = why_not_a_reproduction(runs, named.group(1) if named else "")
            if not problem:
                judged = self.brain.ask(
                    "check the test against the issue",
                    "checker",
                    questions.judge_test(self.issue, test),
                    questions.Judgement,
                )
                if judged.agrees:
                    return Reproduction(path, test, runs)
                problem = f"a second model says that it does not check what the issue describes: {judged.reason}"
            refused.append(problem)
        raise Stopped(
            StopReason.COULD_NOT_REPRODUCE,
            f"I wrote {ATTEMPTS} tests, and none of them shows the bug. The last one: {_first_line(refused[-1])}",
            "A short example that shows the wrong result, and the version that you use, would help.",
        )

    def _agree_that_it_is_no_bug(self, code: str, reason: str) -> None:
        """Stop when both models say that the code does what its documentation says."""
        question = questions.judge_documentation(self.issue, code)
        judged = self.brain.ask("check the documentation", "checker", question, questions.Judgement)
        if judged.agrees:
            raise Stopped(StopReason.NOT_A_BUG, f"The code does what its documentation says. {reason}")

    def _fix(
        self,
        project: Project,
        base: Baseline,
        test: Reproduction,
        code: str,
        paths: list[str],
        files: Mapping[str, str],
    ) -> tuple[dict[str, str], Proof]:
        refused: list[str] = []
        reason = StopReason.NO_VALID_FIX
        while len(refused) < ATTEMPTS:
            question = questions.write_fix(self.issue, code, test.code, test.output, refused)
            answer = self.brain.ask("write the fix", "writer", question, questions.Fix)
            try:
                fix = apply(answer.edits, files, paths)
            except BadEdit as error:
                refused.append(str(error))
                continue
            change = patch.check(diff(files, {**fix, **test.files}))
            problems = rules.broken_rules(change, test.path, test.code)
            if problems:
                refused.append(problems[0])
                continue
            proof = prove(self.runner, project, base, test.runs, fix, test.files)
            self.commands += [run.command for run in proof.after]
            if proof.complete:
                self.record.change = f"{answer.cause.rstrip('.')}. {answer.change.rstrip('.')}."
                return fix, proof
            if proof.broken:
                reason = StopReason.BROKE_OTHER_TESTS
                refused.append(f"it broke tests that passed before: {', '.join(proof.broken[:3])}")
            else:
                reason = StopReason.NO_VALID_FIX
                refused.append(
                    f"the new test still fails: {_first_line(failures(proof.after)[0].message) if failures(proof.after) else 'no result'}"
                )
        raise Stopped(
            reason, f"I tried {ATTEMPTS} fixes, and none of them passed. The last problem: {_first_line(refused[-1])}"
        )

    def _challenge(
        self, project: Project, test: Reproduction, fix: Mapping[str, str], files: Mapping[str, str], example: str
    ) -> str:
        """Let a different model attack the patch. Its concerns count only when a test confirms them."""
        found = self.brain.ask(
            "look for mistakes", "checker", questions.find_concerns(self.issue, diff(files, fix)), questions.Concerns
        )
        code = "\n".join(f"=== {path}\n{text}" for path, text in fix.items())
        path = test.path.replace("issue", "extra", 1)
        checked = 0
        for concern in found.concerns[:2]:
            question = questions.test_concern(self.issue, code, example, concern, path)
            answer = self.brain.ask("turn a concern into a test", "writer", question, questions.ExtraTest)
            if not answer.expected_result_is_known or not answer.code.strip() or not parses(path, answer.code):
                continue
            extra = run_tests(self.runner, project, {**fix, path: answer.code}, path)
            self.commands.append(extra.command)
            real = [case for case in failures([extra]) if case.error_type in {"AssertionError", "Failed"}]
            if not extra.cases or (failures([extra]) and not real):
                continue
            checked += 1
            if real:
                judged = self.brain.ask(
                    "check the extra test",
                    "checker",
                    questions.judge_test(self.issue, answer.code),
                    questions.Judgement,
                )
                if judged.agrees:
                    raise Stopped(
                        StopReason.NO_VALID_FIX,
                        f"The fix passes the new test but is still wrong in another case: {concern[:200]}",
                    )
        return f"A second model raised {len(found.concerns)} concerns. {checked} could be tested, and none showed a mistake."

    def _keep(self, test: Reproduction, fix: Mapping[str, str], proof: Proof, files: Mapping[str, str]) -> None:
        self.record.test_path = test.path
        self.record.patch = diff(files, {**fix, **test.files})
        self.record.proof = proof
        self.record.unchecked = [*UNCHECKED]
        if proof.unstable:
            self.record.unchecked.append(
                f"{len(proof.unstable)} existing tests that sometimes fail without any change."
            )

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


def _example(files: Mapping[str, str], paths: list[str]) -> str:
    """Return the existing test file that is closest to the code, or the shortest one."""
    tests = {path: text for path, text in files.items() if rules.is_test_file(path)}
    names = {Path(path).stem for path in paths}
    near = [path for path in tests if any(name in Path(path).stem for name in names)]
    chosen = min(near or tests, key=lambda path: len(tests[path]), default="")
    return tests[chosen][:2500] if chosen else "(there are no tests yet)"


def _first_line(text: str) -> str:
    return text.strip().split("\n", 1)[0][:300]


def _last_line(text: str) -> str:
    return text.strip().rsplit("\n", 1)[-1][:300]
