"""The data that moves between the steps and jobs of a run."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SEARCH = "Look for mistakes in the fix"
"""The name of the step in which a second model attacks a proven fix."""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StopReason(StrEnum):
    UNCLEAR_REPORT = "unclear_report"
    NOT_A_BUG = "not_a_bug"
    UNSUPPORTED_PROJECT = "unsupported_project"
    SETUP_FAILED = "setup_failed"
    COULD_NOT_REPRODUCE = "could_not_reproduce"
    NO_VALID_FIX = "no_valid_fix"
    BROKE_OTHER_TESTS = "broke_other_tests"
    PROTECTED_FILES = "protected_files"
    BUDGET_USED = "budget_used"
    UNSAFE_REQUEST = "unsafe_request"
    RUN_FAILED = "run_failed"


class Stopped(Exception):
    """Ends a run without a pull request."""

    def __init__(self, reason: StopReason, detail: str, help_wanted: str = "") -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail
        self.help_wanted = help_wanted


class Issue(Strict):
    """An issue as it was when the label was added."""

    repository: str = Field(pattern=r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
    number: int = Field(ge=1)
    title: str
    body: str
    labels: list[str] = []
    base_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    labelled_by: str


class Outcome(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"


class TestCase(Strict):
    __test__ = False

    id: str
    outcome: Outcome
    error_type: str = ""
    message: str = ""


class CommandResult(Strict):
    command: str
    exit_code: int
    seconds: float
    output: str
    stopped_by: Literal["", "time", "output"] = ""


class SuiteRun(Strict):
    command: CommandResult
    cases: list[TestCase]

    def ids(self, outcome: Outcome) -> set[str]:
        return {case.id for case in self.cases if case.outcome is outcome}


class Proof(Strict):
    """The three checks. A pull request needs all of them."""

    test_ids: list[str]
    before: list[SuiteRun]
    after: list[SuiteRun]
    passed_before: int
    still_passing: int
    broken: list[str]
    unstable: list[str]
    broken_output: str = ""
    """What the broken tests said."""
    checks: list[str] = []
    """The repository's own linters and type checkers that ran."""
    findings: list[str] = []
    """What those checks report now and did not report before."""

    @property
    def complete(self) -> bool:
        return (
            len(self.before) == len(self.after) == 3
            and bool(self.test_ids)
            and all(fails_for_real(run, self.test_ids) for run in self.before)
            and all(set(self.test_ids) <= run.ids(Outcome.PASSED) for run in self.after)
            and not any(run.ids(Outcome.FAILED) | run.ids(Outcome.ERROR) for run in self.after)
            and not self.broken
            and not self.findings
            and self.still_passing == self.passed_before > 0
        )


def fails_for_real(run: SuiteRun, test_ids: list[str]) -> bool:
    """At least one new test fails, and none of them is broken, skipped or missing."""
    seen = {case.id: case.outcome for case in run.cases}
    outcomes = {seen.get(test_id) for test_id in test_ids}
    return Outcome.FAILED in outcomes and outcomes <= {Outcome.FAILED, Outcome.PASSED}


class Usage(Strict):
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


class ModelCall(Strict):
    """One question to a model, with everything needed to replay it."""

    purpose: str
    model: str
    prompt: str
    answer: str
    input_tokens: int
    output_tokens: int
    seconds: float


class Step(Strict):
    name: str
    summary: str
    seconds: float
    ok: bool
    commands: list[CommandResult] = []
    model_calls: list[ModelCall] = []


class RunRecord(Strict):
    """Everything that happened in one run."""

    version: Literal[1] = 1
    id: str
    issue: Issue
    started_at: str
    seconds: float = 0
    models: dict[str, str]
    status: Literal["proven", "stopped"] = "stopped"
    stop_reason: StopReason | None = None
    stop_detail: str = ""
    help_wanted: str = ""
    problem: str = ""
    change: str = ""
    unchecked: list[str] = []
    test_path: str = ""
    patch: str = ""
    proof: Proof | None = None
    usage: Usage = Usage()
    steps: list[Step] = []
