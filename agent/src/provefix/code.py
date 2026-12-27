"""Lists the functions and classes in a repository with tree-sitter."""

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser

SKIPPED_FOLDERS = {"node_modules", "dist", "build", "vendor", "third_party", "site-packages", "docs", "examples"}
MAX_FILE_BYTES = 400_000
KINDS = {
    "function_definition": "function",
    "class_definition": "class",
    "function_declaration": "function",
    "generator_function_declaration": "function",
    "class_declaration": "class",
    "method_definition": "function",
    "variable_declarator": "function",
    "assignment_expression": "function",
    "pair": "function",
    "field_definition": "function",
    "public_field_definition": "function",
}
NAME_AND_VALUE = {
    "variable_declarator": ("name", "value"),
    "assignment_expression": ("left", "right"),
    "pair": ("key", "value"),
    "field_definition": ("property", "value"),
    "public_field_definition": ("name", "value"),
}
"""Other ways to give a function a name in JavaScript. They count only when the value is a function or a class."""


@dataclass(frozen=True)
class Symbol:
    path: str
    name: str
    kind: str
    first_line: int
    last_line: int
    text: str


@cache
def _parser(suffix: str) -> Parser | None:
    language = {
        ".py": tree_sitter_python.language,
        ".js": tree_sitter_javascript.language,
        ".jsx": tree_sitter_javascript.language,
        ".mjs": tree_sitter_javascript.language,
        ".cjs": tree_sitter_javascript.language,
        ".ts": tree_sitter_typescript.language_typescript,
        ".mts": tree_sitter_typescript.language_typescript,
        ".cts": tree_sitter_typescript.language_typescript,
        ".tsx": tree_sitter_typescript.language_tsx,
    }.get(suffix)
    return Parser(Language(language())) if language else None


def source_files(root: Path) -> dict[str, str]:
    """Return the text of every source file, by relative path. Links are never followed."""
    found = {}
    for folder, folders, names in root.walk(follow_symlinks=False):
        folders[:] = sorted(f for f in folders if not f.startswith(".") and f not in SKIPPED_FOLDERS)
        for name in sorted(names):
            path = folder / name
            if _parser(path.suffix) is None or path.is_symlink() or path.stat().st_size > MAX_FILE_BYTES:
                continue
            if name.endswith((".min.js", ".d.ts")):
                continue
            text = read_text(path)
            if text is not None:
                found[path.relative_to(root).as_posix()] = text
    return found


def read_text(path: Path) -> str | None:
    """Return the text with its own line endings, or None when it is not UTF-8. Such a file cannot be patched safely."""
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return None


def symbols(path: str, text: str) -> list[Symbol]:
    parser = _parser(Path(path).suffix)
    if parser is None:
        return []
    source = text.encode()
    return [_symbol(path, source, node) for node in _walk(parser.parse(source).root_node) if _is_symbol(node)]


def documentation(path: str, text: str) -> str:
    """Return only the comments and docstrings of a file. A line of code does not say what the code should do."""
    parser = _parser(Path(path).suffix)
    if parser is None:
        return ""
    source = text.encode()
    said = [
        source[node.start_byte : node.end_byte].decode("utf-8", "replace")
        for node in _walk(parser.parse(source).root_node)
        if node.type == "comment"
        or (node.type == "string" and node.parent is not None and node.parent.type == "expression_statement")
    ]
    return "\n".join(said)


def parses(path: str, text: str) -> bool:
    """Return whether a file has no syntax error."""
    parser = _parser(Path(path).suffix)
    return parser is None or not parser.parse(text.encode()).root_node.has_error


def _walk(root: Node) -> Iterator[Node]:
    waiting = [root]
    while waiting:
        node = waiting.pop()
        yield node
        waiting.extend(reversed(node.children))


def _is_symbol(node: Node) -> bool:
    if node.type not in KINDS or _name(node) is None:
        return False
    if node.type not in NAME_AND_VALUE:
        return True
    value = node.child_by_field_name(NAME_AND_VALUE[node.type][1])
    return value is not None and value.type in {"arrow_function", "function_expression", "class"}


def _name(node: Node) -> Node | None:
    """Return the name of a function. For ``exports.area = ...`` this is ``area``."""
    name = node.child_by_field_name(NAME_AND_VALUE.get(node.type, ("name",))[0])
    return name.child_by_field_name("property") if name and name.type == "member_expression" else name


def _symbol(path: str, source: bytes, node: Node) -> Symbol:
    name = _name(node)
    whole = node.parent if node.parent and node.parent.type in {"decorated_definition", "export_statement"} else node
    label = source[name.start_byte : name.end_byte].decode("utf-8", "replace") if name else ""
    return Symbol(
        path=path,
        name=label,
        kind=KINDS[node.type],
        first_line=whole.start_point.row + 1,
        last_line=whole.end_point.row + 1,
        text=source[whole.start_byte : whole.end_byte].decode("utf-8", "replace"),
    )
