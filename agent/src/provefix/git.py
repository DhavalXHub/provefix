"""Git commands on a checkout that Provefix made itself. Hooks are switched off everywhere."""

import base64
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from provefix.patch import FileChange, check
from provefix.types import Stopped, StopReason

SAFE = ["-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "protocol.ext.allow=never"]
BOT = ["-c", "user.name=provefix[bot]", "-c", "user.email=provefix@users.noreply.github.com"]


def git(tree: Path, *args: str, stdin: str | None = None) -> str:
    done = subprocess.run(  # noqa: S603
        ["git", *SAFE, *BOT, *args],  # noqa: S607
        cwd=tree,
        input=stdin.encode() if stdin is not None else None,
        capture_output=True,
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {done.stderr.decode('utf-8', 'replace')[:500]}")
    return done.stdout.decode("utf-8", "replace")


def recent_files(tree: Path, commits: int = 20) -> list[str]:
    """Return the files that the last commits changed."""
    names = git(tree, "log", f"-{commits}", "--name-only", "--relative", "--format=", "--", ".").splitlines()
    return list(dict.fromkeys(name for name in names if name))


def apply_patch(tree: Path, patch: str, folder: str = "") -> None:
    """Apply a patch. Its paths start at ``folder``."""
    git(tree, "apply", "--whitespace=nowarn", *([f"--directory={folder}"] if folder else []), "-", stdin=patch)


def apply_checked(tree: Path, patch: str, folder: str = "") -> list[FileChange]:
    """Check a patch and apply it. Git must see the same files and the same number of lines as the check did."""
    changes = check(patch)
    checked = {f"{len(change.added)}\t{len(change.removed)}\t{change.path}" for change in changes}
    if {line for line in git(tree, "apply", "--numstat", "-z", "-", stdin=patch).split("\0") if line} != checked:
        raise Stopped(StopReason.PROTECTED_FILES, "the patch changes more than it shows")
    apply_patch(tree, patch, folder)
    return changes


def patched_files(tree: Path, patch: str) -> dict[str, str]:
    """Apply a patch to a copy, and return the new text of every file that it changes."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        copy = Path(folder) / "patched"
        shutil.copytree(tree, copy, symlinks=True)
        return {change.path: (copy / change.path).read_bytes().decode() for change in apply_checked(copy, patch)}


def sign_in(token: str) -> None:
    """Let the git commands of this process push to GitHub. The token is never written to a file."""
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    os.environ["GIT_CONFIG_COUNT"] = "1"
    os.environ["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
    os.environ["GIT_CONFIG_VALUE_0"] = f"AUTHORIZATION: basic {basic}"
