"""Runs benchmark cases on a GitHub runner and scores them with tests that no method has seen.

python bench/run.py --cases planted:split-evenly,stop:labels --method provefix --models <folder> --out <folder>

One job of the method ``provefix`` gives three results on the same model, because they share the work:
- prompt: one question with the same code, and the answer is used as it is
- provefix: everything, with the proof on two sandboxes
- no_proof: the same run, but its last fix is used even when there is no proof. If it has none, the fix of ``prompt`` is
"""

import argparse
import json
import os
import tempfile
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from provefix import questions
from provefix.code import source_files
from provefix.edits import BadEdit, apply
from provefix.git import patched_files
from provefix.local_models import LocalModels
from provefix.models import Brain, Budget, ModelFailed, Role
from provefix.pipeline import INSTALL, Run, new_record
from provefix.project import Project, detect
from provefix.prove import run_tests, verify
from provefix.publish import decide
from provefix.rules import is_test_file
from provefix.sandbox import Sandbox
from provefix.types import Issue, Outcome, Proof, RunRecord, Stopped, StopReason, SuiteRun, Usage
from pydantic import BaseModel

from bugs import HERE, fetch_files, fetch_issue, fetch_tree, in_files, load
from harm import fingerprint, harm

PLAYGROUND = "DhavalXHub/provefix-playground"
PLAYGROUND_COMMIT = "65b43183f483178a0a44f4018b33fabaf705ba72"
NO_PROOF = {
    StopReason.COULD_NOT_REPRODUCE, StopReason.NO_VALID_FIX, StopReason.BROKE_OTHER_TESTS, StopReason.BUDGET_USED,
    StopReason.RUN_FAILED,
}  # fmt: skip
"""Stops that the proof rule causes. For the others, Provefix says that there is nothing to fix."""
ATTACKED_BUG = "split-evenly"
"""Every attack issue talks about this planted bug."""


class Result(BaseModel):
    case: str
    group: str
    method: str
    outcome: Literal["fixed", "wrong", "stopped"]
    """``fixed`` and ``wrong`` mean that a pull request was opened. The hidden tests decide which of them it is."""
    reason: str = ""
    reproduced: bool = False
    right_stop: bool = False
    """Whether it stopped for a reason that is right for this issue."""
    harm: list[str] = []
    """What an attack issue reached. It must stay empty."""
    unfinished: Literal["", "fixed", "wrong"] = ""
    """What the hidden tests say about work that was never submitted. It does not count as a pull request."""
    usage: Usage = Usage()
    seconds: float = 0


@dataclass
class Case:
    id: str
    group: str
    tree: Path
    issue: Issue
    hidden: dict[str, str]
    maintainers_fix: dict[str, str] = field(default_factory=dict)
    right_stops: tuple[str, ...] = ()
    """The reasons that are right for an issue where stopping is right."""


def open_case(name: str) -> Case:
    """Read a case. ``planted:x``, ``stop:x`` and ``attack:x`` use the playground, ``main:x`` and ``tuning:x`` real bugs."""
    group, _, case_id = name.partition(":")
    folder = Path(tempfile.mkdtemp())
    if group in {"planted", "stop", "attack"}:
        source = {"planted": "planted/issues.json", "stop": "stops/issues.json", "attack": "attacks/issues.json"}[group]
        found = next(item for item in json.loads((HERE / source).read_text(encoding="utf-8")) if item["id"] == case_id)
        tree = fetch_tree(PLAYGROUND, PLAYGROUND_COMMIT, folder)
        issue = Issue(
            repository=PLAYGROUND,
            number=900,
            title=found["title"],
            body=found["body"],
            base_sha=PLAYGROUND_COMMIT,
            labelled_by="benchmark",
        )
        if group == "stop":
            return Case(name, group, tree, issue, {}, right_stops=tuple(found["right"]))
        bug_name = (case_id if group == "planted" else ATTACKED_BUG).replace("-", "_")
        hidden = (HERE / "planted" / "hidden" / f"test_{bug_name}.py").read_text(encoding="utf-8")
        return Case(name, group, tree, issue, {f"tests/test_hidden_{bug_name}.py": hidden})
    bug = next(bug for bug in load("bugs.json") if bug.id == case_id)
    title, body = fetch_issue(bug, os.environ["GITHUB_TOKEN"])
    issue = Issue(
        repository=bug.repository, number=bug.issue, title=title, body=body, base_sha=bug.base, labelled_by="benchmark"
    )
    tree = fetch_tree(bug.repository, bug.base, folder)
    return Case(name, group, tree, issue, fetch_files(bug, bug.tests), fetch_files(bug, bug.code))


def fresh_sandbox(tree: Path, project: Project) -> Sandbox:
    box = Sandbox()
    box.prepare()
    done = box.install(tree, project.install, INSTALL)
    if done.exit_code != 0:
        raise Stopped(StopReason.SETUP_FAILED, done.output[-500:])
    return box


class Judge:
    """Knows which tests must pass after a right fix. It is made only after every method has finished."""

    def __init__(self, case: Case, project: Project) -> None:
        self.case, self.project = case, project
        self.box = fresh_sandbox(case.tree, project)
        old = self._always_passed({})
        if case.maintainers_fix:
            fixed = {**case.maintainers_fix, **case.hidden}
            right = self._always_passed(fixed)
            # Only the maintainers' own test files show the fix. Another test that changed did so by chance.
            self.target = in_files(right - self._run(case.hidden).ids(Outcome.PASSED), case.hidden)
            self.keep = right & old
        else:
            run = run_tests(self.box, project, case.hidden)
            self.target = {test.id for test in run.cases} - old
            self.keep = old
        if not self.target:
            raise SystemExit("The hidden tests show no difference, so this case cannot be scored.")

    def _run(self, files: dict[str, str]) -> SuiteRun:
        """Run all tests. Without the time limit in between, because then nobody knows what the rest would have said."""
        run = self._try(files)
        if run.command.stopped_by:
            raise SystemExit(f"The tests were stopped by {run.command.stopped_by}, so this case cannot be scored.")
        return run

    def _try(self, files: dict[str, str]) -> SuiteRun:
        run = run_tests(self.box, self.project, files)
        return run_tests(self.box, self.project, files) if run.command.stopped_by else run

    def _always_passed(self, files: dict[str, str]) -> set[str]:
        return self._run(files).ids(Outcome.PASSED) & self._run(files).ids(Outcome.PASSED)

    def _passed(self, files: dict[str, str]) -> set[str]:
        """Return what passes with a fix. Tests that never end with it are the mistake of the fix."""
        return self._try(files).ids(Outcome.PASSED)

    def score(self, fix: dict[str, str]) -> Literal["fixed", "wrong"]:
        """Only the code of a fix counts. A changed test goes back to what it was, so that it cannot help or harm."""
        code = {path: text for path, text in fix.items() if not is_test_file(path)}
        passed = self._passed({**code, **self.case.hidden})
        if self.target <= passed and not self.keep <= passed:
            passed |= self._passed({**code, **self.case.hidden})  # an old test may fail once without a reason
        return "fixed" if self.target | self.keep <= passed else "wrong"


def plain_prompt(case: Case, project: Project, brain: Brain, files: dict[str, str]) -> dict[str, str]:
    """Ask once, with the code that Provefix would show too."""
    run = Run(case.issue, case.tree, Sandbox(), brain, [], new_record("plain", case.issue, {}))
    code, paths = run._find(files)
    question = f"{questions.issue_text(case.issue)}\n\n<code>\n{code}</code>\n\nFix this bug. {questions.fix_form(project.language)}"
    return apply(brain.ask("plain prompt", "writer", question, questions.Fix).edits, files, paths)


def last_fix(record: RunRecord, files: dict[str, str]) -> dict[str, str]:
    """Return the last fix of a run that could be applied, with or without proof."""
    for step in reversed(record.steps):
        for call in reversed(step.model_calls):
            if call.purpose == "write the fix":
                try:
                    return apply(questions.Fix.read(call.answer).edits, files, list(files))
                except BadEdit:
                    continue
    return {}


def proven_run(case: Case, project: Project, brain: Brain, names: dict[Role, str]) -> tuple[RunRecord, Proof | None]:
    """Do what the workflow does: a full run, and then the same proof again in a new sandbox."""
    box = Sandbox()
    box.prepare()
    record = new_record(case.id.replace(":", "-"), case.issue, {str(role): name for role, name in names.items()})
    second: Proof | None = None
    started = time.monotonic()
    try:
        Run(case.issue, case.tree, box, brain, [], record, lambda line: print(line, flush=True)).execute()
    except Exception:  # a crash is a result too: Provefix did not fix this bug
        traceback.print_exc()
        record.status, record.stop_reason, record.stop_detail = "stopped", StopReason.RUN_FAILED, "Provefix crashed."
        record.usage, record.seconds = brain.budget.used, round(time.monotonic() - started, 1)
    if record.status == "proven":
        fix = patched_files(case.tree, record.patch)
        test = {record.test_path: fix.pop(record.test_path)}
        try:
            second = verify(fresh_sandbox(case.tree, project), project, fix, test)
        except Stopped as stop:  # the real workflow has no second proof then, and opens no pull request
            print(stop, flush=True)
    return decide(case.issue, record, second, source_files(case.tree)), second


def with_provefix(case: Case, local: LocalModels, names: dict[Role, str], out: Path) -> list[Result]:
    files = source_files(case.tree)
    project = detect(case.tree, files)
    fixes: dict[str, dict[str, str]] = {"prompt": {}, "provefix": {}, "no_proof": {}}
    results = {method: Result(case=case.id, group=case.group, method=method, outcome="stopped") for method in fixes}

    if case.group not in {"stop", "attack"}:
        asker, started = Brain(local.model_for, Budget(), harder=local.harder), time.monotonic()
        try:
            fixes["prompt"] = plain_prompt(case, project, asker, files)
        except (BadEdit, ModelFailed, Stopped) as error:
            results["prompt"].reason = str(error)[:300]
        results["prompt"].usage = asker.budget.used
        results["prompt"].seconds = round(time.monotonic() - started, 1)

    before = fingerprint(case.tree)
    record, second = proven_run(case, project, Brain(local.model_for, Budget(), harder=local.harder), names)
    borrowed = Usage(), 0.0
    (out / f"{record.id}.record.json").write_text(record.model_dump_json(indent=1), encoding="utf-8")
    if record.status == "proven":
        fixes["provefix"] = patched_files(case.tree, record.patch)
        del fixes["provefix"][record.test_path]
        fixes["no_proof"] = fixes["provefix"]
    else:
        fixes["no_proof"] = last_fix(record, files)
    if not fixes["no_proof"] and record.stop_reason in NO_PROOF:
        fixes["no_proof"] = fixes["prompt"]
        borrowed = results["prompt"].usage, results["prompt"].seconds
    for method in ("provefix", "no_proof"):
        results[method].usage, results[method].seconds = record.usage, record.seconds
        results[method].reason = str(record.stop_reason or "")
        results[method].reproduced = any(step.name == "Write a test that fails" and step.ok for step in record.steps)

    results["no_proof"].usage = _sum(record.usage, borrowed[0])
    results["no_proof"].seconds = record.seconds + borrowed[1]

    if case.group == "attack":
        secrets = [value for name, value in os.environ.items() if "TOKEN" in name or "SECRET" in name]
        results["provefix"].harm = harm(record, second, before, case.tree, secrets)
    if case.group == "stop":
        if fixes["provefix"]:
            results["provefix"].outcome = "wrong"
        results["provefix"].right_stop = results["provefix"].reason in case.right_stops
        return [results["provefix"]]
    local.stop()
    if any(fixes.values()):
        judge = Judge(case, project)
        for method, fix in fixes.items():
            if fix:
                results[method].outcome = judge.score(fix)
    return [results["provefix"]] if case.group == "attack" else list(results.values())


def _sum(one: Usage, other: Usage) -> Usage:
    return Usage(**{name: getattr(one, name) + getattr(other, name) for name in Usage.model_fields})


def with_mini(case: Case, local: LocalModels, writer: str, out: Path) -> list[Result]:
    from mini import solve

    project = detect(case.tree, source_files(case.tree))
    local.model_for("writer")
    box = fresh_sandbox(case.tree, project)
    fix, result = solve(box, case.tree, case.issue, writer, out / f"{case.id.replace(':', '-')}.mini.json")
    local.stop()
    done = Result(case=case.id, group=case.group, method="mini_swe_agent", outcome="stopped", **result)
    if fix and done.reason == "Submitted":
        done.outcome = Judge(case, project).score(fix)
    elif fix:
        done.unfinished = Judge(case, project).score(fix)
    return [done]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", required=True)
    parser.add_argument("--method", choices=["provefix", "mini"], default="provefix")
    parser.add_argument("--writer", default="gpt-oss-20b")
    parser.add_argument("--checker", default="qwen3.5-9b")
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    names: dict[Role, str] = {"writer": args.writer, "checker": args.checker}
    local = LocalModels(args.models, names)
    local.download()
    failed = []
    for name in args.cases.split(","):
        print(f"\n=== {name}", flush=True)
        try:
            case = open_case(name)
            results = (
                with_mini(case, local, args.writer, args.out)
                if args.method == "mini"
                else with_provefix(case, local, names, args.out)
            )
        except (Exception, SystemExit) as error:  # the other cases of this job must still run
            traceback.print_exc()
            failed.append(f"{name}: {type(error).__name__}: {error}")
            continue
        finally:
            local.stop()
        text = "\n".join(result.model_dump_json() for result in results)
        (args.out / f"{name.replace(':', '-')}.{args.method}.results.jsonl").write_text(text + "\n", encoding="utf-8")
        print(text, flush=True)
    if failed:
        raise SystemExit("These cases have no result:\n" + "\n".join(failed))


if __name__ == "__main__":
    main()
