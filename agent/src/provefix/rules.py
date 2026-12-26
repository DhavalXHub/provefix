"""Fixed rules for a patch. They run before any model gives an opinion."""

import ast
import re

from provefix.patch import FileChange

SKIPS = re.compile(
    r"pytest\.(mark\.)?(skip|xfail|importorskip)|unittest\.(skip|expectedFailure)|\b(it|test|describe)\.(skip|todo|only)\b"
    r"|\bx(it|describe|test)\(",
)
SWALLOWED = re.compile(
    r"except(\s+(Base)?Exception(\s+as\s+\w+)?)?\s*:\s*(pass|\.\.\.)?\s*$|catch\s*(\(\w*\))?\s*\{\s*\}"
)
TEST_AWARE = re.compile(r"PYTEST_CURRENT_TEST|sys\.modules|_called_from_test|NODE_ENV\W+test|VITEST|JEST_WORKER_ID")
MIN_COPIED_TEXT = 4


def is_test_file(path: str) -> bool:
    parts = path.lower().split("/")
    name = parts[-1]
    return (
        any(part in {"test", "tests", "__tests__", "spec"} for part in parts[:-1])
        or name.startswith("test_")
        or bool(re.search(r"(_test\.py|\.(test|spec)\.[cm]?[jt]sx?)$", name))
    )


def broken_rules(changes: list[FileChange], test_path: str, test_code: str) -> list[str]:
    """Return every rule that the fix breaks. The new test itself is not part of the fix."""
    problems = []
    for change in changes:
        if change.path == test_path:
            continue
        added = "\n".join(change.added)
        if is_test_file(change.path):
            problems.append(f"{change.path}: the fix changes an existing test")
        if SKIPS.search(added):
            problems.append(f"{change.path}: the fix skips a test")
        if any(SWALLOWED.search(line) for line in change.added):
            problems.append(f"{change.path}: the fix hides an error")
        if TEST_AWARE.search(added):
            problems.append(f"{change.path}: the fix behaves differently while it is being tested")
        copied = copied_values(change, test_code)
        if copied:
            problems.append(f"{change.path}: the fix contains a value copied from the test: {copied[0]}")
        if not "".join(change.added).strip() and not "".join(change.removed).strip():
            problems.append(f"{change.path}: the change is only white space")
    return problems


def copied_values(change: FileChange, test_code: str) -> list[str]:
    """Return texts and unusual numbers that the fix shares with the test and that were not in the old lines."""
    old = "\n".join(change.removed)
    added = "\n".join(change.added)
    found = []
    for value in literals(test_code):
        shown = repr(value)
        if isinstance(value, str):
            present = value in added and value not in old
        else:
            present = bool(re.search(rf"(?<![\w.]){re.escape(shown)}(?![\w.])", added)) and shown not in old
        if present:
            found.append(shown)
    return found


def literals(code: str) -> list[str | int | float]:
    """Return texts of 4 or more characters, and numbers that nobody writes by accident."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        quoted = re.findall(r"""["'`]([^"'`\n]{4,})["'`]""", code)
        numbers = [int(number) for number in re.findall(r"(?<![\w.])\d{3,9}(?![\w.])", code)]
        return [*dict.fromkeys(quoted), *(number for number in dict.fromkeys(numbers) if _unusual(number))]
    imported = {
        name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import | ast.ImportFrom)
        for alias in node.names
        for name in (alias.name, getattr(node, "module", None) or "")
    }
    values: list[str | int | float] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or isinstance(node.value, bool):
            continue
        value = node.value
        long_text = isinstance(value, str) and len(value.strip()) >= MIN_COPIED_TEXT and value not in imported
        if long_text or (isinstance(value, int | float) and _unusual(value)):
            values.append(value)  # type: ignore[arg-type]
    return list(dict.fromkeys(values))


def _unusual(number: float) -> bool:
    return abs(number) > 100 and number not in {
        128,
        200,
        255,
        256,
        365,
        400,
        404,
        500,
        512,
        1000,
        1024,
        3600,
        10000,
        65535,
    }
