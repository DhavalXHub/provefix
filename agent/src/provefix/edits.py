"""Applies exact search-and-replace edits and turns the result into a diff that git can apply."""

import difflib
import re
from collections.abc import Mapping, Sequence

from provefix.code import parses
from provefix.questions import Edit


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
        count = text.count(edit.search) if edit.search else 0
        if not count and re.search(r"^[-+]\s", edit.search, re.MULTILINE):
            raise BadEdit("the edit was written as a diff. Write the code lines alone, without - or + in front of them")
        if count != 1:
            raise BadEdit(f"the search text for {path} appears {count} times, and it must appear exactly once")
        changed[path] = text.replace(edit.search, edit.replace)
    changed = {path: text for path, text in changed.items() if text != files[path]}
    if not changed:
        raise BadEdit("the edits change nothing")
    for path, text in changed.items():
        if parses(path, files[path]) and not parses(path, text):
            raise BadEdit(f"{path} has a syntax error after the edit. Check the indentation, and write no diff marks")
    return changed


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
