"""Reads unified diffs and refuses the ones that Provefix must never publish."""

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from provefix.types import Stopped, StopReason

MAX_FILES = 5
MAX_LINES = 200

PROTECTED_NAMES = {
    "conftest.py", "setup.py", "setup.cfg", "pyproject.toml", "tox.ini", "noxfile.py", "pytest.ini", "makefile",
    "dockerfile", "pipfile", "package.json", "tsconfig.json", "codeowners", "sitecustomize.py", "usercustomize.py",
    "hatch_build.py", "poetry.lock", "uv.lock", "pdm.lock", "pipfile.lock", "package-lock.json", "npm-shrinkwrap.json", "yarn.lock",
    "pnpm-lock.yaml", "bun.lock", "bun.lockb",
}  # fmt: skip
PROTECTED_PATTERN = re.compile(
    r"(^requirements.*\.(txt|in)$)|(^constraints.*\.txt$)|(\.pth$)|(^environment\.ya?ml$)|(^action\.ya?ml$)|(^tsconfig\..*json$)"
    r"|(^(jest|vite|vitest|babel|webpack|rollup|eslint|karma|playwright)[.-](config|conf|setup|workspace)\.)|(^(setuptests|gulpfile|gruntfile)\.)",
    re.IGNORECASE,
)
HEADER = re.compile(r"^diff --git a/(?P<old>.+) b/(?P<new>.+)$")
ALLOWED_META = re.compile(r"^(index [0-9a-f]+\.\.[0-9a-f]+( 100644)?|new file mode 100644|--- .*|\+\+\+ .*)$")


@dataclass(frozen=True)
class FileChange:
    path: str
    added: tuple[str, ...]
    removed: tuple[str, ...]
    is_new: bool


def protected(path: str) -> str | None:
    """Return why a path may not be changed, or None when it may."""
    pure = PurePosixPath(path)
    if not path or path.startswith("/") or any(char in "\\:`" or ord(char) < 32 for char in path):
        return "is not a plain relative path"
    if ".." in pure.parts:
        return "leaves the repository"
    if any(part.startswith(".") for part in pure.parts):
        return "is hidden, or in a hidden folder"
    name = pure.name.lower()
    if name in PROTECTED_NAMES or PROTECTED_PATTERN.search(name):
        return "controls dependencies, the build or the tests"
    if "requirements" in pure.parts[:-1] and name.endswith((".txt", ".in")):
        return "controls dependencies, the build or the tests"
    if "node_modules" in pure.parts:
        return "is a dependency"
    return None


def parse(diff: str) -> list[FileChange]:
    """Read a text diff. Anything other than plain edits to plain files is refused."""
    changes: list[FileChange] = []
    path = ""
    added: list[str] = []
    removed: list[str] = []
    is_new = False
    in_hunk = False

    def finish() -> None:
        if path:
            changes.append(FileChange(path, tuple(added), tuple(removed), is_new))

    for line in diff.removesuffix("\n").split("\n"):
        header = HEADER.match(line)
        if header:
            finish()
            if header["old"] != header["new"]:
                raise Stopped(StopReason.PROTECTED_FILES, "the patch renames a file")
            path, added, removed, is_new, in_hunk = header["new"], [], [], False, False
        elif not path:
            raise Stopped(StopReason.PROTECTED_FILES, "the patch does not start with a file header")
        elif line.startswith("@@ "):
            in_hunk = True
        elif in_hunk:
            if line.startswith("+"):
                added.append(line[1:])
            elif line.startswith("-"):
                removed.append(line[1:])
            elif not line.startswith((" ", "\\")) and line:
                raise Stopped(StopReason.PROTECTED_FILES, "the patch has a line that is not a text change")
        elif ALLOWED_META.match(line):
            is_new = is_new or line.startswith("new file")
            if line.startswith(("--- ", "+++ ")) and line[4:] not in {"/dev/null", f"a/{path}", f"b/{path}"}:
                raise Stopped(StopReason.PROTECTED_FILES, "the patch names two different files")
            if line == "+++ /dev/null":
                raise Stopped(StopReason.PROTECTED_FILES, "the patch deletes a file")
        else:
            raise Stopped(StopReason.PROTECTED_FILES, f"the patch does more than change text: {line[:60]}")
    finish()
    return changes


def check(diff: str) -> list[FileChange]:
    """Return the changes, or stop the run when the patch breaks a limit."""
    changes = parse(diff)
    if not changes:
        raise Stopped(StopReason.NO_VALID_FIX, "the patch is empty")
    for change in changes:
        reason = protected(change.path)
        if reason:
            raise Stopped(StopReason.PROTECTED_FILES, f"{change.path} {reason}")
    if len(changes) > MAX_FILES:
        raise Stopped(StopReason.NO_VALID_FIX, f"the patch changes {len(changes)} files, and the limit is {MAX_FILES}")
    lines = sum(len(change.added) + len(change.removed) for change in changes)
    if lines > MAX_LINES:
        raise Stopped(StopReason.NO_VALID_FIX, f"the patch changes {lines} lines, and the limit is {MAX_LINES}")
    return changes
