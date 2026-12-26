"""Opens the draft pull request or leaves the comment, and saves the run for the website.

Everything that comes from the earlier jobs is checked again here, because repository code ran on those machines.
"""

import json
import shutil
import sys
from collections.abc import Mapping
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from provefix import patch, rules, words
from provefix.git import apply_checked, git
from provefix.github import GitHub
from provefix.types import CommandResult, Issue, Outcome, Proof, RunRecord, Stopped, StopReason, SuiteRun

RUNS_BRANCH = "provefix-runs"
PUBLIC_OUTPUT = 3000
ENOUGH_TESTS = 0.9
"""The two machines have different processors, so a few tests may run on only one of them."""


class PublicRun(BaseModel):
    """What the website shows about one run."""

    model_config = ConfigDict(extra="forbid")

    record: RunRecord
    second: Proof | None
    pull_request: str = ""
    comment: str = ""
    workflow_run: str = ""
    planted: bool = False


def decide(issue: Issue, record: RunRecord, second: Proof | None, files: Mapping[str, str]) -> RunRecord:
    """Return the record, turned into a stop when anything about the proof is missing or does not fit.

    ``files`` is the code before the change.
    """
    if record.issue != issue:
        raise ValueError("the run record belongs to a different issue")
    if record.status != "proven":
        return record
    problem = _missing_proof(record, second, files)
    if not problem:
        return record
    reason = StopReason.PROTECTED_FILES if problem.startswith("protected") else StopReason.NO_VALID_FIX
    return record.model_copy(
        update={"status": "stopped", "stop_reason": reason, "stop_detail": problem.removeprefix("protected: ")}
    )


def _missing_proof(record: RunRecord, second: Proof | None, files: Mapping[str, str]) -> str:
    if record.proof is None or not record.proof.complete:
        return "The first machine did not finish the proof."
    if second is None:
        return "The second machine did not finish the proof."
    if not second.complete:
        return "The second machine did not get the same result, so the fix is not proven."
    if second.test_ids != record.proof.test_ids:
        return "The second machine ran a different test."
    if _errors(second) != _errors(record.proof):
        return "The new test failed in a different way on the second machine."
    if second.passed_before < record.proof.passed_before * ENOUGH_TESTS:
        return f"Only {second.passed_before} of {record.proof.passed_before} tests passed on the second machine before the change."
    try:
        changes = patch.check(record.patch)
    except Stopped as stop:
        return f"protected: {stop.detail}"
    test = [change for change in changes if change.path == record.test_path]
    if len(test) != 1 or not test[0].is_new or not rules.is_test_file(record.test_path):
        return "The patch does not add the test that was proven."
    problems = rules.broken_rules(changes, record.test_path, "\n".join(test[0].added), files)
    return problems[0] if problems else ""


def _errors(proof: Proof) -> set[str]:
    return {case.error_type for run in proof.before for case in run.cases if case.outcome is Outcome.FAILED}


def publish(
    github: GitHub,
    tree: Path,
    record: RunRecord,
    second: Proof | None,
    page: str,
    base: str,
    workflow_run: str,
    branch: str,
    folder: str = "",
) -> PublicRun:
    """Open the pull request or leave the comment. A proven run without a pull request means that GitHub refused it."""
    run = PublicRun(record=record, second=second, workflow_run=workflow_run, planted="planted" in record.issue.labels)
    if record.status == "proven" and second is not None:
        text = words.pull_request(record, second, page, folder)
        git(tree, "switch", "--create", branch)
        changes = apply_checked(tree, record.patch, folder)
        # With --force, because the new test counts even when .gitignore has a rule for its folder.
        git(tree, "add", "--force", "--", *(f"{folder}/{change.path}" if folder else change.path for change in changes))
        git(tree, "commit", "--no-verify", "-m", words.title(record), "-m", f"Proof: {page}")
        try:
            git(tree, "push", "origin", branch)
            run.pull_request = github.draft_pull_request(words.title(record), text, branch, base)
        except RuntimeError as error:
            sys.stderr.write(f"{error}\n")
            run.comment = github.comment(record.issue.number, words.not_opened(branch, page))
    else:
        run.comment = github.comment(record.issue.number, words.stopped(record, page))
    return run


def save_for_website(remote: str, folder: Path, run: PublicRun) -> None:
    """Add the run to a branch that holds only run records. Another run may save at the same time, so try again."""
    for attempt in range(5):
        clone = folder / f"runs-{attempt}"
        clone.mkdir(parents=True)
        git(clone, "init", "--quiet", "--initial-branch", RUNS_BRANCH)
        git(clone, "remote", "add", "origin", remote)
        if git(clone, "ls-remote", "--heads", "origin", RUNS_BRANCH):
            git(clone, "fetch", "--quiet", "--depth=1", "origin", RUNS_BRANCH)
            git(clone, "reset", "--quiet", "--hard", "FETCH_HEAD")
        write_run(clone, run)
        git(clone, "add", "--all")
        git(clone, "commit", "--quiet", "--no-verify", "-m", f"Save run {run.record.id}")
        try:
            git(clone, "push", "--quiet", "origin", RUNS_BRANCH)
        except RuntimeError:
            shutil.rmtree(clone, ignore_errors=True)
            continue
        return
    raise RuntimeError("the run could not be saved")


def write_run(folder: Path, run: PublicRun) -> None:
    (folder / "runs").mkdir(exist_ok=True)
    public = shortened(run)
    (folder / "runs" / f"{run.record.id}.json").write_text(public.model_dump_json(), encoding="utf-8")
    index = folder / "index.json"
    entries = json.loads(index.read_text(encoding="utf-8")) if index.exists() else []
    entries = [entry for entry in entries if entry["id"] != run.record.id]
    entries.append(summary(run))
    entries.sort(key=lambda entry: entry["started_at"], reverse=True)
    index.write_text(json.dumps(entries, indent=1) + "\n", encoding="utf-8")


def summary(run: PublicRun) -> dict[str, object]:
    """The few facts that the list of runs shows."""
    record, proof = run.record, run.record.proof
    return {
        "id": record.id,
        "repository": record.issue.repository,
        "issue": record.issue.number,
        "title": record.issue.title[:200],
        "status": record.status,
        "stop_reason": record.stop_reason,
        "started_at": record.started_at,
        "seconds": record.seconds,
        "planted": run.planted,
        "tests": proof.passed_before if proof else 0,
        "pull_request": run.pull_request,
    }


def shortened(run: PublicRun) -> PublicRun:
    """Keep the public file small. The full output stays in the workflow's artifact."""
    copy = run.model_copy(deep=True)

    def cut(command: CommandResult) -> None:
        if len(command.output) > PUBLIC_OUTPUT:
            command.output = (
                f"{command.output[:PUBLIC_OUTPUT]}\n[{len(command.output) - PUBLIC_OUTPUT} characters left out]"
            )

    def cut_suite(suite: SuiteRun) -> None:
        cut(suite.command)
        suite.cases = suite.cases[:20]

    for step in copy.record.steps:
        for command in step.commands:
            cut(command)
    for proof in (copy.record.proof, copy.second):
        for suite in [*proof.before, *proof.after] if proof else []:
            cut_suite(suite)
    return copy
