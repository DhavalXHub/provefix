"""Applies the patches that a model writes, and turns the result into a diff that git can apply.

Models write good ``-`` and ``+`` lines and bad line numbers. So the numbers are ignored: the old lines of each hunk
must appear exactly once in the file, and the new lines take their place.
"""

import ast
import difflib
import re
from collections.abc import Mapping, Sequence

from provefix.code import parses
from provefix.questions import Edit

HEADER = re.compile(
    r"^(\*\*\*( |$)|diff --git |index [0-9a-f]+\.\.|--- (a/|b/|/dev/null)|\+\+\+ (a/|b/|/dev/null)|\\ No newline)"
)
IMPORT = re.compile(r"^(import|from) ")
type Hunk = list[tuple[str, str]]
"""The lines of a part of a patch, each with its sign: ``-``, ``+`` or a space."""


class BadEdit(Exception):
    """An edit that cannot be applied. The message tells the model what to correct."""


def apply(edits: Sequence[Edit], files: Mapping[str, str], allowed: Sequence[str]) -> dict[str, str]:
    """Return the new text of every changed file."""
    if not edits:
        raise BadEdit("there was no edit")
    changed: dict[str, str] = {}
    for edit in edits:
        path = edit.path.removeprefix("./")
        if path not in allowed:
            raise BadEdit(f"{path} is not one of the files that were shown")
        text = changed.get(path, files[path])
        windows = 0 < text.count("\n") == text.count("\r\n")
        lines = (text.replace("\r\n", "\n") if windows else text).split("\n")
        for hunk in _hunks(edit.patch, path):
            lines = _replace(lines, hunk)
        changed[path] = ("\r\n" if windows else "\n").join(lines)
    changed = {path: text for path, text in changed.items() if text != files[path]}
    if not changed:
        raise BadEdit("the patch changes nothing")
    for path, text in changed.items():
        problem = _syntax_error(path, files[path], text)
        if problem:
            raise BadEdit(f"{path} has a syntax error after the edit: {problem}")
    return changed


def _hunks(patch: str, path: str) -> list[Hunk]:
    """Return every hunk that changes something."""
    hunks: list[Hunk] = [[]]
    for line in patch.strip("\n").split("\n"):
        if HEADER.match(line) or line in {f"--- {path}", f"+++ {path}"}:
            continue
        if line.startswith("@@"):
            hunks.append([])
            continue
        hunks[-1].append((line[0], line[1:]) if line[:1] in {"-", "+", " "} else (" ", line))
    return [hunk for hunk in hunks if any(sign != " " for sign, _ in hunk)]


def _replace(lines: list[str], hunk: Hunk) -> list[str]:
    """Put a hunk in its place. Only when it fits nowhere, empty lines may differ from those in the file.

    Models often write one empty line where the file has two.
    """
    old = [(sign, text) for sign, text in hunk if sign != "+"]
    if not any(text.strip() for _, text in old):
        new = [text for sign, text in hunk if sign == "+" and text.strip()]
        if new and all(IMPORT.match(line) for line in new):
            at = _first_import(lines)
            return [*lines[:at], *new, *lines[at:]]
        raise BadEdit(
            "a part of the patch only adds lines. Add the unchanged line before them, so that their place is clear"
        )
    every = range(len(lines))
    filled = [number for number in every if lines[number].strip()]
    places = _places(lines, every, old) or _places(lines, filled, [part for part in old if part[1].strip()])
    if len(places) != 1:
        shown = "\n".join([text for _, text in old if text.strip()][:6])
        found = (
            "do not appear in the file"
            if not places
            else f"appear {len(places)} times. Add unchanged lines around them"
        )
        raise BadEdit(f"these old lines {found}:\n{shown}")
    ((start, shift),) = places
    done, at = lines[:start], start
    for sign, text in hunk:
        if sign == "+":
            done.append(shift + text if text.strip() else text)
            continue
        empty = next((number for number in range(at, len(lines)) if lines[number].strip()), len(lines))
        if text.strip():
            done += lines[at:empty] + ([lines[empty]] if sign == " " else [])
            at = empty + 1
        elif at < empty:
            done += [lines[at]] if sign == " " else []
            at += 1
    return done + lines[at:]


def _places(lines: list[str], numbers: Sequence[int], old: Hunk) -> list[tuple[int, str]]:
    """Return where the old lines stand, and the indentation that they miss there. Only these lines are looked at."""
    spans = (numbers[start : start + len(old)] for start in range(len(numbers) - len(old) + 1))
    found = ((span[0], _shift([lines[number] for number in span], old)) for span in spans)
    return [(start, shift) for start, shift in found if shift is not None]


def _shift(lines: list[str], old: Hunk) -> str | None:
    """Return the indentation that is missing in front of every line of a patch, or None when the lines are different.

    Unchanged lines come from the file, so with a ``-`` line next to them their own indentation does not matter. Models
    often forget the space that marks them, and then one space is missing.
    """
    missing: dict[str, set[str]] = {"-": set(), " ": set()}
    for line, (sign, wanted) in zip(lines, old, strict=True):
        if line.strip() != wanted.strip():
            return None
        if line.strip():
            exact = line.rstrip().endswith(wanted.rstrip())
            missing[sign].add(line.rstrip().removesuffix(wanted.rstrip()) if exact else "different")
    known = missing["-"] or missing[" "]
    if known in ({" "}, {"", " "}) and not missing["-"]:
        return ""
    return known.pop() if len(known) == 1 and known != {"different"} else None


def _first_import(lines: list[str]) -> int:
    """Return the place for a new import: before the first one, or after the lines that must stay at the top."""
    top = next((number for number, line in enumerate(lines) if not line.startswith("#")), len(lines))
    try:
        body = ast.parse("\n".join(lines)).body
    except (SyntaxError, ValueError, RecursionError, MemoryError):  # not Python
        return next((number for number, line in enumerate(lines) if IMPORT.match(line)), top)
    for number, node in enumerate(body):
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            top = node.end_lineno or 0
        elif isinstance(node, ast.Import | ast.ImportFrom):
            return node.lineno - 1
        elif number == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            top = node.end_lineno or 0
    return top


def _syntax_error(path: str, old: str, new: str) -> str:
    """Return the syntax error that the edit brought in, or an empty text."""
    if parses(path, old) and not parses(path, new):
        return _python_error(new) or "the code cannot be read"
    return _python_error(new) if path.endswith(".py") and not _python_error(old) else ""


def _python_error(text: str) -> str:
    try:
        ast.parse(text)
    except SyntaxError as error:
        line = text.split("\n")[(error.lineno or 1) - 1] if error.lineno else ""
        return f"line {error.lineno}: {error.msg}: {line.strip()[:120]}"
    except (ValueError, RecursionError, MemoryError):
        return "the code cannot be read"
    return ""


def diff(old: Mapping[str, str], new: Mapping[str, str]) -> str:
    """Return a git patch from the old texts to the new ones. Files that are not in ``old`` are created."""
    return "".join(_file_diff(path, old.get(path), new[path]) for path in sorted(new) if old.get(path) != new[path])


def _file_diff(path: str, old: str | None, new: str) -> str:
    before = "/dev/null" if old is None else f"a/{path}"
    lines = difflib.unified_diff(_lines(old or ""), _lines(new), before, f"b/{path}")
    header = f"diff --git a/{path} b/{path}\n" + ("new file mode 100644\n" if old is None else "")
    return header + "".join(
        line if line.endswith("\n") else f"{line}\n\\ No newline at end of file\n" for line in lines
    )


def _lines(text: str) -> list[str]:
    """Split only at line feeds, as git does."""
    parts = text.split("\n")
    return [f"{part}\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])
