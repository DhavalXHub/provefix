"""Runs the tests and collects the proof. The work job and the verify job both use this code."""

from collections.abc import Mapping
from dataclasses import dataclass

from provefix.junit import parse
from provefix.project import REPORT, Project
from provefix.sandbox import Limits, Runner
from provefix.types import Outcome, Proof, Stopped, StopReason, SuiteRun, TestCase, fails_for_real

REPEATS = 3
SUITE = Limits(seconds=300)
ONE_FILE = Limits(seconds=90)
NOT_THE_BUG = {
    "SyntaxError", "IndentationError", "TabError", "ImportError", "ModuleNotFoundError", "NameError", "FileNotFoundError",
    "ReferenceError", "Timeout",
}  # fmt: skip


@dataclass(frozen=True)
class Baseline:
    runs: tuple[SuiteRun, SuiteRun]

    @property
    def passed(self) -> set[str]:
        return self.runs[0].ids(Outcome.PASSED) & self.runs[1].ids(Outcome.PASSED)

    @property
    def unstable(self) -> set[str]:
        return self.runs[0].ids(Outcome.PASSED) ^ self.runs[1].ids(Outcome.PASSED)


def run_tests(runner: Runner, project: Project, files: Mapping[str, str], only: str = "") -> SuiteRun:
    script = project.test_script((only,) if only else ())
    result, report = runner.run(files, script, ONE_FILE if only else SUITE, REPORT)
    return SuiteRun(command=result, cases=parse(report) or [])


def baseline(runner: Runner, project: Project) -> Baseline:
    """Run the existing tests twice, to know which ones pass and which ones change their mind."""
    first = run_tests(runner, project, {})
    if first.command.stopped_by == "time":
        raise Stopped(StopReason.SETUP_FAILED, "The existing tests take longer than 5 minutes.")
    if not first.cases:
        raise Stopped(
            StopReason.SETUP_FAILED,
            f"The existing tests do not run. The command ended with code {first.command.exit_code}.",
        )
    if not first.ids(Outcome.PASSED):
        raise Stopped(
            StopReason.SETUP_FAILED, "None of the existing tests pass, so I cannot tell whether a fix breaks something."
        )
    return Baseline((first, run_tests(runner, project, {})))


def why_not_a_reproduction(runs: list[SuiteRun], issue_error: str) -> str:
    """Return why a test does not show the bug, or an empty text when it does."""
    ids = [case.id for case in runs[0].cases]
    if runs[0].command.stopped_by:
        return "the test did not finish"
    if not ids:
        return f"no test ran: {runs[0].command.output[-600:]}"
    if not all(fails_for_real(run, ids) for run in runs):
        cases = [case for run in runs for case in run.cases]
        broken = next((case for case in cases if case.outcome in {Outcome.ERROR, Outcome.SKIPPED}), None)
        if broken:
            return f"the test itself is broken: {broken.error_type} {broken.message[:400]}"
        return "the test passes on the code as it is now, so it does not show the bug"
    for case in failures(runs):
        if case.error_type in NOT_THE_BUG and case.error_type != issue_error:
            return f"the test fails with {case.error_type}, which is a mistake in the test: {case.message[:400]}"
        if issue_error and case.error_type not in {issue_error, "AssertionError", "Failed"}:
            return f"the test fails with {case.error_type}, but the issue reports {issue_error}"
        if not issue_error and case.error_type not in {"AssertionError", "Failed"}:
            return (
                f"the test fails with {case.error_type}, but the issue describes a wrong result: {case.message[:400]}"
            )
    return ""


def failures(runs: list[SuiteRun]) -> list[TestCase]:
    return [case for run in runs for case in run.cases if case.outcome is Outcome.FAILED]


def prove(
    runner: Runner,
    project: Project,
    base: Baseline,
    before: list[SuiteRun],
    fix: Mapping[str, str],
    test: Mapping[str, str],
) -> Proof:
    """Check the fix: the new test passes three times, and everything that passed before still passes."""
    (test_path,) = test
    patched = {**fix, **test}
    after = [run_tests(runner, project, patched, test_path) for _ in range(REPEATS)]
    whole = run_tests(runner, project, patched)
    passed = base.passed
    still = passed & whole.ids(Outcome.PASSED)
    return Proof(
        test_ids=[case.id for case in before[0].cases],
        before=before,
        after=after,
        passed_before=len(passed),
        still_passing=len(still),
        broken=sorted(passed - still)[:50],
        unstable=sorted(base.unstable)[:50],
    )


def verify(runner: Runner, project: Project, fix: Mapping[str, str], test: Mapping[str, str]) -> Proof:
    """Repeat the whole proof from nothing."""
    (test_path,) = test
    base = baseline(runner, project)
    before = [run_tests(runner, project, test, test_path) for _ in range(REPEATS)]
    return prove(runner, project, base, before, fix, test)
