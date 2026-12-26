"""The commands that the workflow runs. There is one for each job, and one to replay a run."""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path, PurePosixPath

from provefix.code import source_files
from provefix.git import apply_checked, git, recent_files, sign_in
from provefix.github import GitHub
from provefix.local_models import LocalModels
from provefix.models import Brain, Budget, Role, openai_compatible, recorded
from provefix.pipeline import INSTALL, Run, new_record
from provefix.project import detect
from provefix.prove import verify
from provefix.publish import decide, publish, save_for_website
from provefix.sandbox import Sandbox
from provefix.types import Issue, Proof, RunRecord, Stopped, StopReason

LABEL = "provefix"
RUN_ID = re.compile(r"[\w.-]+-\d+-\d+", re.ASCII)


def say(line: str) -> None:
    sys.stdout.write(f"{line}\n")
    sys.stdout.flush()


def intake(args: argparse.Namespace) -> None:
    """Accept a run only when a person with write access added the label. Uses the issue text from the event itself."""
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    repository = event["repository"]["full_name"]
    person = event["sender"]["login"]
    refusal = ""
    if event.get("action") != "labeled" or event["label"]["name"] != LABEL:
        refusal = "This is not a new provefix label."
    elif "pull_request" in event["issue"]:
        refusal = "The label is on a pull request, not on an issue."
    elif not GitHub(repository, os.environ["GITHUB_TOKEN"]).may_write(person):
        refusal = f"{person} cannot write to this repository, so the label does not start a run."
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write(f"accepted={'false' if refusal else 'true'}\n")
    if refusal:
        say(refusal)
        return
    issue = Issue(
        repository=repository,
        number=event["issue"]["number"],
        title=event["issue"]["title"],
        body=event["issue"]["body"] or "",
        labels=[label["name"] for label in event["issue"]["labels"]],
        base_sha=os.environ["GITHUB_SHA"],
        labelled_by=person,
    )
    _write(args.out / "issue.json", issue.model_dump_json(indent=1))
    say(f"Accepted issue {issue.number} from {person}.")


def work(args: argparse.Namespace) -> None:
    issue = Issue.model_validate_json(args.issue.read_text(encoding="utf-8"))
    names: dict[Role, str] = {"writer": args.writer, "checker": args.checker}
    if names["writer"] == names["checker"]:
        raise SystemExit("The model that checks a fix must be different from the one that wrote it.")
    local = LocalModels(args.models, names)
    base_url, key = os.environ.get("PROVEFIX_MODEL_BASE_URL", ""), os.environ.pop("PROVEFIX_MODEL_API_KEY", "")
    if key and base_url:
        brain = Brain(lambda role: openai_compatible(names[role], base_url, key), Budget(), native_schema=False)
    else:
        local.download()
        brain = Brain(local.model_for, Budget(), harder=local.harder)
    record = new_record(args.id, issue, {str(role): name for role, name in names.items()})
    sandbox = Sandbox()
    sandbox.prepare()
    try:
        tree = _project_folder(args)
        Run(issue, tree, sandbox, brain, recent_files(tree), record, say).execute()
    finally:
        local.stop()
    _write(args.out / "record.json", record.model_dump_json(indent=1))
    say(f"Result: {record.status} {record.stop_reason or ''}")


def check_again(args: argparse.Namespace) -> None:
    """Repeat the proof on a fresh machine, with no model and no key."""
    record = RunRecord.model_validate_json(args.record.read_text(encoding="utf-8"))
    if record.status != "proven":
        say("The run stopped, so there is nothing to verify.")
        return
    tree = _project_folder(args)
    files = source_files(tree)
    patched = args.out / "patched"
    shutil.copytree(tree, patched, symlinks=True)
    changes = apply_checked(patched, record.patch)
    changed = {change.path: (patched / change.path).read_bytes().decode() for change in changes}
    test = {record.test_path: changed.pop(record.test_path)}
    project = detect(tree, files)
    sandbox = Sandbox()
    sandbox.prepare()
    installed = sandbox.install(tree, project.install, INSTALL)
    if installed.exit_code != 0:
        raise SystemExit(f"The project could not be installed: {installed.output[-1000:]}")
    proof = verify(sandbox, project, changed, test)
    _write(args.out / "second.json", proof.model_dump_json(indent=1))
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write(f"proof={_fingerprint(args.out / 'second.json')}\n")
    say(
        f"The second proof is {'complete' if proof.complete else 'NOT complete'}: {proof.still_passing} of {proof.passed_before} tests still pass."
    )


def publish_run(args: argparse.Namespace) -> None:
    issue = Issue.model_validate_json(args.issue.read_text(encoding="utf-8"))
    # The machine that ran the models could upload a file with this name too. Only the second machine knows the hash.
    real = args.second.exists() and _fingerprint(args.second) == os.environ.get("SECOND_PROOF", "")
    second = Proof.model_validate_json(args.second.read_text(encoding="utf-8")) if real else None
    record = new_record(args.id, issue, {})
    try:
        files = source_files(_project_folder(args))
        if not args.record.exists():
            raise Stopped(
                StopReason.RUN_FAILED, "The run ended before it could save a result. The workflow log says why."
            )
        record = decide(issue, RunRecord.model_validate_json(args.record.read_text(encoding="utf-8")), second, files)
    except Stopped as stop:
        record.stop_reason, record.stop_detail, record.help_wanted = stop.reason, stop.detail, stop.help_wanted
    # When only this job runs again, the number of the attempt at the end of the id is higher than in the record.
    run_id, _, attempt = args.id.rpartition("-")
    if record.id.rpartition("-")[0] != run_id or not RUN_ID.fullmatch(record.id):
        raise SystemExit("The run record has the wrong id.")
    branch = f"provefix/issue-{issue.number}-{run_id.rpartition('-')[2]}-{attempt}"
    github = GitHub(issue.repository, os.environ["GITHUB_TOKEN"])
    sign_in(os.environ["GITHUB_TOKEN"])
    page = f"{args.site.rstrip('/')}/#/runs/{record.id}" if args.site else args.workflow_run
    run = publish(github, args.tree, record, second, page, args.base, args.workflow_run, branch, args.folder)
    save_for_website(git(args.tree, "remote", "get-url", "origin").strip(), args.out, run)
    say(run.pull_request or run.comment)
    if record.status == "proven" and not run.pull_request:
        raise SystemExit("GitHub did not open the pull request.")


def replay(args: argparse.Namespace) -> None:
    """Repeat a run from its record. No model is called. The tests run again in the sandbox."""
    old = RunRecord.model_validate_json(args.record.read_text(encoding="utf-8"))
    calls = [call for step in old.steps for call in step.model_calls]
    record = new_record(old.id, old.issue, old.models)
    sandbox = Sandbox()
    sandbox.prepare()
    tree = _project_folder(args)
    Run(old.issue, tree, sandbox, Brain(recorded(calls), Budget()), recent_files(tree), record, say).execute()
    if (record.status, record.stop_reason, record.patch) != (old.status, old.stop_reason, old.patch):
        raise SystemExit("The replay ended differently.")
    say("The replay ended the same way.")


def _plain_folder(text: str) -> str:
    """Return ``app`` for ``./app/``, and nothing for the whole repository."""
    folder = str(PurePosixPath(text))
    return "" if folder == "." else folder


def _project_folder(args: argparse.Namespace) -> Path:
    """Return the folder of the project. It must be a real folder inside the repository."""
    root = args.tree.resolve()
    folder: Path = (args.tree / args.folder).resolve()
    if not folder.is_dir() or folder != Path(f"{root}/{args.folder}") or ".." in Path(args.folder).parts:
        raise Stopped(
            StopReason.SETUP_FAILED,
            f"There is no folder {args.folder!r} in this repository.",
            "The setting `folder` in the workflow file has to name the folder of the project.",
        )
    return folder


def _fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(prog="provefix", description=__doc__)
    commands = parser.add_subparsers(required=True)
    for name, action, options in (
        ("intake", intake, ("out",)),
        ("work", work, ("issue", "tree", "out", "models")),
        ("verify", check_again, ("record", "tree", "out")),
        ("publish", publish_run, ("issue", "record", "second", "tree", "out")),
        ("replay", replay, ("record", "tree")),
    ):
        command = commands.add_parser(name, help=action.__doc__)
        command.set_defaults(action=action)
        for option in options:
            command.add_argument(f"--{option}", type=Path, required=True)
        if name in {"work", "publish"}:
            command.add_argument("--id", required=True)
        if "tree" in options:
            command.add_argument(
                "--folder", default="", type=_plain_folder, help="the project's folder in the repository"
            )
        if name == "work":
            command.add_argument("--writer", default="gpt-oss-20b")
            command.add_argument("--checker", default="qwen3.5-9b")
        if name == "publish":
            for option in ("site", "base", "workflow-run"):
                command.add_argument(f"--{option}", required=True)
    args = parser.parse_args()
    try:
        args.action(args)
    except Stopped as stop:
        raise SystemExit(str(stop)) from stop
