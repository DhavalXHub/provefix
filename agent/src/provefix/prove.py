"""Runs the tests and collects the proof. The work job and the verify job both use this code."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property

from provefix.project import CHECKED, REPORT, Project
from provefix.reports import parse
from provefix.sandbox import Limits, Runner
from provefix.types import Outcome, Proof, Stopped, StopReason, SuiteRun, TestCase, fails_for_real

REPEATS = 3
TEST_CLASS = re.compile(r"\.[A-Z]\w*(\.[A-Z]\w*)*$")
POSITION = re.compile(r":\d+(:\d+)?:|\(\d+,\d+\):")
SUITE = Limits(seconds=300)
ONE_FILE = Limits(seconds=90)
NOT_THE_BUG = {
    "SyntaxError", "IndentationError", "TabError", "ImportError", "ModuleNotFoundError", "NameError", "FileNotFoundError",
    "ReferenceError", "Timeout",
}  # fmt: skip


@dataclass(frozen=True)
class Baseline:
    runs: tuple[SuiteRun, SuiteRun]
    findings: dict[str, set[str]] = field(default_factory=dict)
    """What each of the repository's own checks reports before any change."""

    @property
    def passed(self) -> set[str]:
        return self.runs[0].ids(Outcome.PASSED) & self.runs[1].ids(Outcome.PASSED)

    @property
    def failing(self) -> set[str]:
        return _failing(self.runs[0]) | _failing(self.runs[1])

    @cached_property
    def _places(self) -> set[str]:
        """The modules, classes and files that the tests are in. An example in a docstring is not in a test file."""
        cases = (case.id.partition("::") for run in self.runs for case in run.cases)
        places = {place for place, _, name in cases if not name.startswith(f"{place}.")}
        return places | {place[: found.start()] for place in places if (found := TEST_CLASS.search(place))}

    def has_tests(self, path: str) -> bool:
        """Return whether a test came from this file, whatever its name is."""
        return not self._places.isdisjoint({path, path.rsplit(".", 1)[0].replace("/", ".")})

    @property
    def unstable(self) -> set[str]:
        return self.runs[0].ids(Outcome.PASSED) ^ self.runs[1].ids(Outcome.PASSED)


def run_tests(runner: Runner, project: Project, files: Mapping[str, str], only: str = "") -> SuiteRun:
    script = project.test_script((only,) if only else ())
    result, report = runner.run(files, script, ONE_FILE if only else SUITE, REPORT)
    return SuiteRun(command=result, cases=parse(report) or [])


def baseline(runner: Runner, project: Project) -> Baseline:
    """Run the existing tests twice, to know which ones pass and which ones change their mind."""
    base = Baseline((_whole_suite(runner, project), _whole_suite(runner, project)), run_checks(runner, project, {}))
    if not base.passed:
        raise Stopped(
            StopReason.SETUP_FAILED, "None of the existing tests pass, so I cannot tell whether a fix breaks something."
        )
    return base


def _whole_suite(runner: Runner, project: Project) -> SuiteRun:
    run = run_tests(runner, project, {})
    if run.command.stopped_by == "time":
        raise Stopped(StopReason.SETUP_FAILED, "The existing tests take longer than 5 minutes.")
    if not run.cases:
        raise Stopped(
            StopReason.SETUP_FAILED,
            f"The existing tests do not run. The command ended with code {run.command.exit_code}.",
        )
    return run


def run_checks(runner: Runner, project: Project, files: Mapping[str, str]) -> dict[str, set[str]]:
    """Run the repository's own linters and type checkers. One that does not work here is left out."""
    findings: dict[str, set[str]] = {}
    for name, script in project.checks:
        # The output goes into a file as well, because the output of a command is cut when it is long.
        whole = f"({script}) >{CHECKED} 2>&1; code=$?; cat {CHECKED}; exit $code"
        result, said = runner.run(files, whole, ONE_FILE, CHECKED)
        found = {POSITION.sub(":", line).strip() for line in said.splitlines() if POSITION.search(line)}
        if not result.stopped_by and (result.exit_code == 0 or found):
            findings[name] = found if result.exit_code else set()
    return findings


def tidy(runner: Runner, project: Project, path: str, code: str) -> str:
    """Let the repository's own linter correct what it can in a new test file, such as the order of the imports."""
    if not project.tidy:
        return code
    _, tidied = runner.run({path: code}, project.tidy.replace("{file}", path), ONE_FILE, path)
    return tidied or code


def new_findings(base: Baseline, now: Mapping[str, set[str]]) -> list[str]:
    """Return what the checks report now and did not report before. Moved lines do not count."""
    return sorted(line for name in base.findings.keys() & now for line in now[name] - base.findings[name])[:20]


def why_not_a_reproduction(runs: list[SuiteRun], issue_errors: set[str]) -> str:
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
        if case.error_type in {"AssertionError", "Failed"} | issue_errors:
            continue
        failure = f"the test fails with {case.error_type or 'an unknown error'}"
        if case.error_type in NOT_THE_BUG:
            return f"{failure}, which is a mistake in the test: {case.message[:400]}"
        reported = " or ".join(sorted(issue_errors)) or "a wrong result"
        return f"{failure}, but the issue reports {reported}: {case.message[:400]}"
    return ""


def _failing(run: SuiteRun) -> set[str]:
    return run.ids(Outcome.FAILED) | run.ids(Outcome.ERROR)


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
    checks = run_checks(runner, project, patched)
    passed = base.passed
    still = passed & whole.ids(Outcome.PASSED)
    # A test that fails now and did not fail before counts too, whatever its name is. It can be the new test, which passes
    # alone and fails with the others, or an old one that changed its name because the new test has the same one.
    alone = {test_id for run in after for test_id in _failing(run)}
    broken = (passed - still) | (_failing(whole) - base.failing - alone)
    return Proof(
        test_ids=[case.id for case in before[0].cases],
        before=before,
        after=after,
        passed_before=len(passed),
        still_passing=len(still),
        broken=sorted(broken)[:50],
        broken_output=_broken_output(whole, broken),
        checks=sorted(base.findings.keys() & checks),
        findings=new_findings(base, checks),
        unstable=sorted(base.unstable)[:50],
    )


def _broken_output(whole: SuiteRun, broken: set[str]) -> str:
    """Say what the broken tests reported, or why the tests did not run at all."""
    if not broken:
        return ""
    bad = [case for case in whole.cases if case.id in broken]
    said = "\n".join(f"{case.id}: {case.message[:500]}" for case in bad)
    return said[:1500] or whole.command.output[-1000:]


def verify(runner: Runner, project: Project, fix: Mapping[str, str], test: Mapping[str, str]) -> Proof:
    """Repeat the whole proof from nothing."""
    (test_path,) = test
    base = baseline(runner, project)
    before = [run_tests(runner, project, test, test_path) for _ in range(REPEATS)]
    return prove(runner, project, base, before, fix, test)
