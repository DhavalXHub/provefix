"""Finds the code that an issue is about. Fixed rules only, so the result can be explained and repeated."""

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from difflib import SequenceMatcher

from provefix.code import Symbol, symbols
from provefix.rules import is_test_file

TRACE_PYTHON = re.compile(r'File "(?P<path>[^"\n]+)", line (?P<line>\d+)')
TRACE_JS = re.compile(r"(?:\(|at )(?P<path>[^\s()]+\.[cm]?[jt]sx?):(?P<line>\d+):\d+")
CODE_SPAN = re.compile(r"`([^`\n]+)`")
CODE_BLOCK = re.compile(r"```[a-z]*\n(.*?)```", re.DOTALL)
CALL = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
IDENTIFIER = re.compile(r"\b[A-Za-z_]\w{2,}\b")
WORD = re.compile(r"[a-z]{4,}")
QUOTED_ERROR = re.compile(r"\b\w*(?:Error|Exception)\b:?\s*([^\n]{6,120})")
CONTEXT_LIMIT = 7000
WHOLE_FILE_LINES = 90
LONG_LINE = 400
"""Longer lines are data, not code that somebody reads."""
COMMON = {
    "self",
    "none",
    "true",
    "false",
    "import",
    "from",
    "print",
    "return",
    "value",
    "values",
    "expected",
    "should",
    "when",
    "that",
    "this",
    "with",
}


@dataclass(frozen=True)
class Candidate:
    symbol: Symbol
    score: float


def rank(issue_text: str, files: dict[str, str], recent: list[str], limit: int = 6) -> list[Candidate]:
    """Return the functions and classes that fit the issue best."""
    traces = [
        (m["path"].replace("\\", "/"), int(m["line"]))
        for m in [*TRACE_PYTHON.finditer(issue_text), *TRACE_JS.finditer(issue_text)]
    ]
    quoted = " ".join([*CODE_SPAN.findall(issue_text), *CODE_BLOCK.findall(issue_text)])
    called = set(CALL.findall(issue_text))
    named = {name for name in IDENTIFIER.findall(quoted) if name.lower() not in COMMON}
    plain = {name for name in IDENTIFIER.findall(issue_text) if "_" in name or re.search(r"[a-z][A-Z]", name)}
    words = Counter(WORD.findall(issue_text.lower()))
    errors = [m.group(1).strip() for m in QUOTED_ERROR.finditer(issue_text)]
    found = []
    for path, text in files.items():
        if is_test_file(path):
            continue
        for symbol in symbols(path, text):
            score = 0.0
            if any(
                path.endswith(p) or p.endswith(path)
                for p, line in traces
                if symbol.first_line <= line <= symbol.last_line
            ):
                score += 10
            if symbol.name in called | plain:
                score += 8
            elif symbol.name in named:
                score += 6
            if any(_shares_text(error, symbol.text) for error in errors):
                score += 5
            overlap = sum(1 for word in set(WORD.findall(f"{symbol.name} {symbol.text}".lower())) if word in words)
            score += min(overlap, 8) * 0.4
            if path in recent:
                score += 0.5
            if symbol.kind == "class":
                score -= 0.5
            if score > 1:
                found.append(Candidate(symbol, round(score, 1)))
    found.sort(key=lambda c: (-c.score, len(c.symbol.text), c.symbol.path, c.symbol.first_line))
    return found[:limit]


def _shares_text(error: str, source: str) -> bool:
    pieces = [piece.strip() for piece in re.split(r"[\d'\"{}:()]+", error)]
    return any(len(piece) >= 8 and piece in source for piece in pieces)


def context(candidates: list[Candidate], files: dict[str, str], limit: int = CONTEXT_LIMIT) -> tuple[str, list[str]]:
    """Return the code that the model may read, and the paths that it may change."""
    parts: list[str] = []
    paths: list[str] = []
    used = 0
    for candidate in candidates:
        path = candidate.symbol.path
        text = files[path]
        if path in paths and len(text.splitlines()) <= WHOLE_FILE_LINES:
            continue
        shown = (
            text
            if len(text.splitlines()) <= WHOLE_FILE_LINES
            else f"{_head(text)}\n...\n{_surrounding(candidate.symbol, text)}"
        )
        shown = "\n".join(line if len(line) <= LONG_LINE else f"{line[:LONG_LINE]} ..." for line in shown.split("\n"))
        if parts and used + len(shown) > limit:
            continue
        shown = shown[: 2 * limit]
        parts.append(f"=== {path}\n{shown.rstrip()}\n")
        used += len(shown)
        if path not in paths:
            paths.append(path)
    return "\n".join(parts).replace("\r\n", "\n"), paths


def changed_code(old: Mapping[str, str], new: Mapping[str, str]) -> str:
    """Return the functions that a fix changes, as they are now."""
    found = []
    for path, text in new.items():
        matcher = SequenceMatcher(None, old.get(path, "").splitlines(), text.splitlines())
        places = [(start, end) for tag, _, _, start, end in matcher.get_opcodes() if tag != "equal"]
        near = [
            symbol
            for symbol in symbols(path, text)
            if any(symbol.first_line <= max(end, start + 1) and start < symbol.last_line for start, end in places)
        ]
        near.sort(key=lambda symbol: len(symbol.text))
        last = len(text.splitlines())
        rest = [
            Symbol(path, "", "", min(start + 1, last), max(end, min(start + 1, last)), "")
            for start, end in places
            if last
        ]
        found += [Candidate(symbol, 0) for symbol in near or rest]
    return context(found, dict(new))[0]


def _head(text: str, lines: int = 25) -> str:
    """The imports and constants at the top of a file."""
    kept = []
    for line in text.splitlines()[:lines]:
        if re.match(r"(async )?def |class |export (default )?(async )?(function|class)", line):
            break
        kept.append(line)
    return "\n".join(kept).rstrip()


def _surrounding(symbol: Symbol, text: str) -> str:
    """The symbol with its original indentation, and the class that it belongs to."""
    lines = text.splitlines()
    first = symbol.first_line - 1
    body = "\n".join(lines[first : min(symbol.last_line, first + 160)])
    indent = len(lines[first]) - len(lines[first].lstrip())
    if indent:
        for line in reversed(lines[:first]):
            if line.startswith("class ") or (
                line.strip().startswith(("class ", "export class ")) and len(line) - len(line.lstrip()) < indent
            ):
                return f"{line}\n    ...\n{body}"
    return body
