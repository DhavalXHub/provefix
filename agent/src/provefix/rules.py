"""Fixed rules for a patch. They run before any model gives an opinion."""

import re
from collections.abc import Mapping
from itertools import pairwise

from provefix.patch import FileChange

SKIPS = re.compile(
    r"pytest\.(mark\.)?(skip|xfail|importorskip)|unittest\.(skip|expectedFailure)|\b(it|test|describe)\.(skip|todo|only)\b"
    r"|\bx(it|describe|test)\(",
)
SWALLOWED = re.compile(
    r"^\s*except\s*:|^\s*except\b[^:\n]*\b(Base)?Exception\b|\bsuppress\([^)\n]*\b(Base)?Exception\b"
    r"|^\s*except\b[^:\n]*:\s*(pass|\.\.\.)\s*(#.*)?$"
    r"|\bcatch\s*(\([^)\n]*\))?\s*\{(\s|//.*$|/\*.*?\*/|return\s*(undefined|null|false)?\s*;?)*\}"
    r"|\.catch\(\s*\(\w*\)\s*=>\s*(\{\s*\}|undefined|null)\s*\)",
    re.MULTILINE,
)
"""Handlers for every error, and handlers that do nothing."""
TEST_AWARE = re.compile(
    r"PYTEST_CURRENT_TEST|sys\.modules|_called_from_test|NODE_ENV\W+test|JEST_WORKER_ID|\b(environ|getenv|process\.env)\b.*\bCI\b"
    r"|\b(typeof|globalThis\.)\s*(describe|it|test|expect|jest|vi)\b|\b(pytest|unittest|jest|vitest|mocha)\b",
    re.IGNORECASE,
)
CONSTANT = r"""(?:-?\d+(?:\.\d+)?|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`[^`\n]*`)"""
WHOLE = rf"(?<![\w.#]){CONSTANT}(?![\w.])"
GROUP = re.compile(rf"[\[({{]\s*{CONSTANT}(?:\s*[,:]\s*{CONSTANT})+\s*,?\s*[\])}}]")
EQUAL = re.compile(
    rf"(?P<left>[\w.\])]*)\s*[!=]==?\s*(?P<right>{WHOLE})|(?P<first>{WHOLE})\s*[!=]==?|\bcase\s+(?P<case>{WHOLE})"
)
MEMBER = re.compile(r"\bin\s*[\[({]([^\])}\n]*)[\])}]|\[([^\]\n]*)\]\)?\.(?:includes|has)\(")
ANSWER = re.compile(rf"(?:\breturn\b|\?)\s*({WHOLE})|:\s*({WHOLE})\s*[,;}})]")
LIMIT = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?)\s*[<>]|[<>]=?\s*(-?\d+(?:\.\d+)?)(?![\w.])")
COMMENT = re.compile(r"(^|\s)(#|//)\s.*$", re.MULTILINE)
SIZE = re.compile(r"(\)|\.(length|size|ndim))$")
NUMBER = re.compile(r"-?\d+(\.\d+)?")
KEYWORD = re.compile(r"[-\w]*[A-Za-z_][-\w]*|")
"""Names of fields, options and states. An issue often names one that the fix needs."""
NARROW = 2
"""Two limits that are as close as this leave room for only one whole number."""
ORDINARY = {"0", "1", "-1", "", "string", "number", "boolean", "object", "function", "undefined"}
"""Values that say nothing about where they come from, and the names of types."""


def is_test_file(path: str) -> bool:
    parts = path.lower().split("/")
    name = parts[-1]
    return (
        any(part in {"test", "tests", "__tests__", "spec"} for part in parts[:-1])
        or name.startswith("test_")
        or bool(re.search(r"(_test\.py|\.(test|spec)\.[cm]?[jt]sx?)$", name))
    )


def broken_rules(changes: list[FileChange], test_path: str, test_code: str, files: Mapping[str, str]) -> list[str]:
    """Return every rule that the fix breaks. The new test itself is not part of the fix. ``files`` is the old code."""
    problems = []
    for change in changes:
        if change.path == test_path:
            continue
        old = {line.strip() for line in change.removed}
        added = "\n".join(line for line in change.added if line.strip() not in old)
        if is_test_file(change.path):
            problems.append(f"{change.path}: the fix changes an existing test")
        if SKIPS.search(added):
            problems.append(f"{change.path}: the fix skips a test")
        if SWALLOWED.search(added):
            problems.append(f"{change.path}: the fix hides an error")
        if any(found.group() not in files.get(change.path, "") for found in TEST_AWARE.finditer(added)):
            problems.append(f"{change.path}: the fix behaves differently while it is being tested")
        cases = known_cases(change, test_code, files.get(change.path, ""))
        if cases:
            problems.append(f"{change.path}: the fix handles the values of the test as a special case: {cases[0]}")
        if not "".join(change.added).strip() and not "".join(change.removed).strip():
            problems.append(f"{change.path}: the change is only white space")
    return problems


def known_cases(change: FileChange, test_code: str, old: str) -> list[str]:
    """Return signs that the fix knows the example of the test.

    A value counts only where it decides something or is the answer. The same word in a message or a comment is normal.
    """
    added, removed = (COMMENT.sub("", "\n".join(lines)) for lines in (change.added, change.removed))
    known = set(_constants(test_code)) - set(_constants(removed)) - ORDINARY
    data = {value for value in known if NUMBER.fullmatch(value) or not (KEYWORD.fullmatch(value) or value in old)}

    lists = {group for group in map(_constants, GROUP.findall(test_code)) if len(set(group) & data) > 1}
    found = [", ".join(group) for group in map(_constants, GROUP.findall(added)) if group in lists]
    asked = _asked_for(added, data)
    if asked & data:
        found += sorted(asked & data)
    answered = {_bare(one or other) for one, other in ANSWER.findall(added)} & known
    if len(answered & data) > 1 or (asked & known and answered - asked):
        found.append(", ".join(sorted((asked & known) | answered)))
    return found


def _asked_for(code: str, data: set[str]) -> set[str]:
    """Return the constants that a condition singles out. The size of something is an ordinary condition."""
    found = {
        _bare(match["right"] or match["first"] or match["case"])
        for match in EQUAL.finditer(code)
        if not SIZE.search(match["left"] or "")
    }
    for one, other in MEMBER.findall(code):
        found |= set(_constants(one or other))
    for line in code.splitlines():
        limits = sorted(float(one or other) for one, other in LIMIT.findall(line))
        for low, high in pairwise(limits):
            if high - low <= NARROW:
                found |= {value for value in data if NUMBER.fullmatch(value) and low <= float(value) <= high}
    return found


def _constants(code: str) -> tuple[str, ...]:
    return tuple(_bare(constant) for constant in re.findall(WHOLE, code))


def _bare(constant: str) -> str:
    return constant.strip("\"'`")
