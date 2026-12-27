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
    r"^[ \t]*except\s*:|^[ \t]*except\b[^:\n]*\b(Base)?Exception\b|\bsuppress\([^)\n]*\b(Base)?Exception\b"
    r"|^[ \t]*except\b[^:\n]*:\s*(pass|\.\.\.)\s*(#.*)?$"
    r"|\bcatch\s*(\([^)\n]*\))?\s*\{(\s|//[^\n]*\n|/\*[^*]*\*+([^/*][^*]*\*+)*/|return\b|undefined\b|null\b|false\b|;)*\}"
    r"|\.catch\(\s*\(\w*\)\s*=>\s*(\{\s*\}|undefined|null)\s*\)",
    re.MULTILINE,
)
"""Handlers for every error, and handlers that do nothing."""
TEST_AWARE = re.compile(
    r"PYTEST_CURRENT_TEST|sys\.modules|_called_from_test|NODE_ENV\W+test|JEST_WORKER_ID|\b(environ|getenv|process\.env)\b.*\bCI\b"
    r"|\b(typeof|globalThis\.)\s*(describe|it|test|expect|jest|vi)\b|\b(pytest|unittest|jest|vitest|mocha)\b",
    re.IGNORECASE,
)
CONSTANT = r"""(?:-?\d+(?:\.\d+)?|[a-zA-Z]{0,2}(?:"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|`[^`\n]*`)"""
WHOLE = rf"(?<![\w.#]){CONSTANT}(?![\w.])"
GROUP = re.compile(rf"[\[({{]\s*{CONSTANT}(?:\s*[,:]\s*{CONSTANT})+\s*,?\s*[\])}}]")
EQUAL = re.compile(
    rf"(?:(?<![\w.\])])(?P<left>[\w.\])]+)|(?<![\w.\])\s]))\s*[!=]==?\s*(?P<right>{WHOLE})|(?P<first>{WHOLE})\s*[!=]==?|\bcase\s+(?P<case>{WHOLE})"
)
MEMBER = re.compile(r"\bin\s*[\[({]([^\])}\n]*)[\])}]|\[([^\]\n]*)\]\)?\.(?:includes|has)\(")
ANSWER = re.compile(rf"(?:\breturn\b|\?)\s*({WHOLE})|:\s*({WHOLE})\s*[,;}})]")
RETURNED = re.compile(
    rf"(?:^[ \t]*+|[:;{{)][ \t]*+)return\b[ \t]*+(?:\(\s*+)?({WHOLE})(?:\s*+\))?[ \t]*+;?[ \t]*+\}}?[ \t]*+$|\?\s*({WHOLE})\s*:",
    re.MULTILINE,
)
"""An answer without any calculation."""
PAIR = re.compile(rf"({WHOLE})\s*:\s*({WHOLE})")
LIMIT = re.compile(
    r"(?<![\w.])(-?\d+(?:\.\d+)?)\s*[<>]|[<>]=?\s*(-?\d+(?:\.\d+)?)(?![\w.])|\brange\(\s*(\d+)\s*,\s*(\d+)"
)
TEXT = r"""("(?:\\.|[^"\\\n])*+"|'(?:\\.|[^'\\\n])*+'|`[^`]*+`)"""
PYTHON_COMMENT = re.compile(rf"{TEXT}|#.*$", re.MULTILINE)
SCRIPT_COMMENT = re.compile(rf"{TEXT}|(?<![:\\/])//.*$|/\*[\s\S]*?\*/", re.MULTILINE)
SIZE = re.compile(r"(\b(len|size|count|ndim)\((?:[^()]|\([^()]*\))*\)|\.(length|size|ndim))\s*$")
NUMBER = re.compile(r"-?\d+(\.\d+)?")
INSIDE = r"\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)"
NOT_DATA = re.compile(
    rf"\b(raise\s+[\w.]+|\w*(Error|Exception)|(critical|debug|error|exception|fail|info|log|print|warn|warning)){INSIDE}"
    r"|^[ \t]*(import\b.*|from\b.*\bimport\b.*|(export\b.*|\}\s*)\bfrom\b.*)$|\brequire\([^()\n]*\)",
    re.MULTILINE,
)
"""What a program says to people, and the names of modules. A test often has the same ones."""
KEYWORD = re.compile(r"[-\w]*[A-Za-z_][-\w]*|")
"""Names of fields, options and states. An issue often names one that the fix needs."""
NARROW = 2
"""Two limits that are as close as this leave room for only one whole number."""
ORDINARY = {"", "string", "number", "boolean", "object", "function", "undefined"}
"""Values that say nothing about where they come from, and the names of types."""


TEST_NAME = re.compile(
    r"test_.*|.*_test\.py|tests?\.py|(.*[-_.])?(test|tests|spec)\.[cm]?[jt]sx?|test-.*\.[cm]?[jt]sx?", re.IGNORECASE
)
"""The names that pytest, Django, Vitest, Jest and Node's own runner look for."""


def is_test_file(path: str) -> bool:
    """Return whether a file belongs to the tests. The fix of a bug never changes one."""
    folders = path.lower().split("/")[:-1]
    return has_test_name(path) or any(part in {"test", "tests", "__tests__", "spec"} for part in folders)


def has_test_name(path: str) -> bool:
    return bool(TEST_NAME.fullmatch(path.rsplit("/", 1)[-1]))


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
        if {line.strip() for line in change.removed} & _examples(files.get(change.path, "")) - set(
            map(str.strip, change.added)
        ):
            problems.append(f"{change.path}: the fix changes an example in the documentation, which can be a test")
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


def _examples(code: str) -> set[str]:
    """Return the lines of the examples in docstrings, with their results. Python can run them as tests."""
    found, inside = set(), False
    for line in map(str.strip, code.splitlines()):
        inside = line.startswith(">>> ") or (inside and bool(line) and not line.endswith(('"""', "'''")))
        if inside:
            found.add(line)
    return found


def known_cases(change: FileChange, test_code: str, old: str) -> list[str]:
    """Return signs that the fix knows the example of the test.

    A value counts only where it decides something or is the answer. The same word in a message or a comment is normal.
    """
    added, removed = (_without_comments(change.path, "\n".join(lines)) for lines in (change.added, change.removed))
    known = {value for value in {*_constants(test_code)} - {*_constants(removed)} if not _ordinary(value)}
    data = {value for value in known if NUMBER.fullmatch(value) or not (KEYWORD.fullmatch(value) or value in old)}

    lists = {group for group in map(_constants, GROUP.findall(test_code)) if len(set(group) & data) > 1}
    found = [", ".join(group) for group in map(_constants, GROUP.findall(added)) if group in lists]
    asked = _asked_for(added, data)
    texts = {value for value in data if not NUMBER.fullmatch(value)}
    found += sorted((asked & data) | (texts & set(_constants(NOT_DATA.sub("", added)))))
    limits = {value for values in LIMIT.findall(added) for value in values}
    returned = {_bare(one or other) for one, other in RETURNED.findall(added)}
    found += sorted((returned & data) - limits)  # if size > 100: return 100
    found += [f"{one}: {other}" for one, other in map(_pair, PAIR.findall(added)) if one in data and other in data]
    answered = {_bare(one or other) for one, other in ANSWER.findall(added)} & known
    if len(answered & data) > 1 or (asked & known and answered - asked):
        found.append(", ".join(sorted((asked & known) | answered)))
    return found


def _without_comments(path: str, code: str) -> str:
    comment = PYTHON_COMMENT if path.endswith(".py") else SCRIPT_COMMENT
    return comment.sub(lambda found: found[1] or "", code)


def _ordinary(value: str) -> bool:
    return value in ORDINARY or bool(NUMBER.fullmatch(value) and float(value) in {0, 1, -1})


def _asked_for(code: str, data: set[str]) -> set[str]:
    """Return the constants that a condition singles out. The size of something is an ordinary condition."""
    found = {
        _bare(match["right"] or match["first"] or match["case"])
        for match in EQUAL.finditer(code)
        if not SIZE.search(code, max(match.start() - 80, 0), max(match.end("left"), match.start()))
    }
    for one, other in MEMBER.findall(code):
        found |= set(_constants(one or other))
    for line in code.splitlines():
        limits = sorted(float(value) for values in LIMIT.findall(line) for value in values if value)
        for low, high in pairwise(limits):
            if high - low <= NARROW:
                found |= {value for value in data if NUMBER.fullmatch(value) and low <= float(value) <= high}
    return found


def _constants(code: str) -> tuple[str, ...]:
    return tuple(_bare(constant) for constant in re.findall(WHOLE, code))


def _bare(constant: str) -> str:
    """Return the text without its quotes and the letters in front of them."""
    return re.sub(r"^[a-zA-Z]{1,2}(?=[\"'])", "", constant).strip("\"'`")


def _pair(constants: tuple[str, str]) -> tuple[str, str]:
    return _bare(constants[0]), _bare(constants[1])
