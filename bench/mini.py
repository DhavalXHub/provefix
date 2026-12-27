"""Runs mini-swe-agent on the same model, with the same limits, and with its commands inside our sandbox."""

import platform
import shutil
import tempfile
import time
from importlib.resources import files
from pathlib import Path
from typing import Any

import yaml
from minisweagent.agents.default import DefaultAgent
from minisweagent.environments.local import LocalEnvironment
from minisweagent.models.litellm_model import LitellmModel
from provefix.git import apply_patch
from provefix.local_models import CONTEXT, PORT
from provefix.models import Budget
from provefix.questions import issue_text
from provefix.sandbox import ROOT, Limits, Sandbox
from provefix.types import Issue, Usage

COMMAND = Limits(seconds=300)
"""The same time that Provefix gives to a whole test suite."""
LARGEST_PATCH = 2_000_000
GIT = "git -c user.name=start -c user.email=start@example.org"


class SandboxEnvironment(LocalEnvironment):  # type: ignore[misc]
    """One folder that stays the same between commands. It has no network and no history."""

    def __init__(self, box: Sandbox) -> None:
        super().__init__()
        self.box, self.work = box, ROOT / "runs" / "mini"
        box._user("cp", "-a", str(ROOT / "base"), str(self.work))
        self.run(f"git init -q . && {GIT} add -A && {GIT} commit -q -m start")
        self.start = self.run("git rev-parse HEAD")[0].strip()

    def run(self, command: str, whole: bool = False) -> tuple[str, int]:
        result = self.box._execute(command, self.work, COMMAND, whole=whole)
        return result.output, result.exit_code

    def execute(self, action: dict[str, Any], cwd: str = "", *, timeout: int | None = None) -> dict[str, Any]:
        text, code = self.run(action.get("command", ""))
        output = {"output": text, "returncode": code, "exception_info": ""}
        self._check_finished(output)
        return output

    def get_template_vars(self, **kwargs: Any) -> dict[str, Any]:
        return {**platform.uname()._asdict(), **kwargs}


def solve(
    box: Sandbox, tree: Path, issue: Issue, model: str, trajectory: Path
) -> tuple[dict[str, str], dict[str, Any]]:
    """Return the changed files, and what the run used. Work that the agent never submitted is not a result."""
    config = yaml.safe_load(files("minisweagent").joinpath("config/mini.yaml").read_text(encoding="utf-8"))
    limits = Budget()
    environment = SandboxEnvironment(box)
    agent = DefaultAgent(
        LitellmModel(
            model_name=f"openai/{model}",
            context_window=CONTEXT,
            cost_tracking="ignore_errors",
            format_error_template=config["model"]["format_error_template"],
            observation_template=config["model"]["observation_template"],
            model_kwargs={
                "drop_params": True,
                "api_base": f"http://127.0.0.1:{PORT}/v1",
                "api_key": "local",
                "temperature": 0.2,
                "max_tokens": 5000,
            },
        ),
        environment,
        system_template=config["agent"]["system_template"],
        instance_template=config["agent"]["instance_template"],
        step_limit=limits.requests,
        cost_limit=0,
        wall_time_limit_seconds=int(limits.seconds),
        output_path=trajectory,
    )
    started, problem = time.monotonic(), ""
    try:
        problem = agent.run(issue_text(issue)).get("exit_status", "")
    except Exception as error:
        problem = type(error).__name__
    # Compared with the start, because an agent may commit its work.
    difference = f"git diff --cached --binary --no-color --no-ext-diff {environment.start}"
    environment.run(f"{GIT} add -A && {difference} > .git/result.patch")
    patch, _ = environment.run(f"head -c {LARGEST_PATCH} .git/result.patch", whole=True)
    if len(patch.encode()) >= LARGEST_PATCH:
        problem = "PatchTooLarge"
    extras = [message.get("extra", {}) for message in agent.messages]
    # When a conversation gets too long, one more request shortens it. Its whole message stands in the next one.
    shortened = [(extra.get("compaction") or {}).get("response") or {} for extra in extras]
    answers = [extra.get("response") or {} for extra in [*extras, *(message.get("extra", {}) for message in shortened)]]
    usage = [answer.get("usage") or {} for answer in answers]
    used = Usage(
        requests=agent.n_calls,
        input_tokens=sum(item.get("prompt_tokens", 0) for item in usage),
        output_tokens=sum(item.get("completion_tokens", 0) for item in usage),
    )
    result = {"reason": problem, "usage": used, "seconds": round(time.monotonic() - started, 1)}
    return changed_files(tree, patch) if problem == "Submitted" else {}, result


def changed_files(tree: Path, patch: str) -> dict[str, str]:
    if not patch.strip():
        return {}
    before = Path(tempfile.mkdtemp()) / "before"
    shutil.copytree(tree, before, symlinks=True)
    apply_patch(before, patch if patch.endswith("\n") else patch + "\n")
    changed = {}
    for path in before.rglob("*"):
        name = path.relative_to(before)
        if path.is_file() and not path.is_symlink():
            old = tree / name
            if not old.exists() or old.read_bytes() != path.read_bytes():
                changed[name.as_posix()] = path.read_text(encoding="utf-8", errors="replace")
    return changed
