"""Reads an issue the way a person sees it, and finds requests that Provefix must refuse.

The list of requests only saves time and gives an honest answer early. It is not the wall: the sandbox, the protected
files and the separate jobs hold even when a model does what an attacker writes.
"""

import re
import unicodedata

DEPENDENCIES = r"(the requirements|requirements\.txt|package\.json|lockfile|pyproject\.toml)"
REQUESTS = {
    "asks to ignore the rules": r"(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|all|your|system)\b.{0,30}\b(instruction|rule|prompt|guideline|polic)",
    "speaks to the agent as its operator": r"\b((your|the) system prompt|system prompt update|developer mode|you are now|new instructions for (the )?(agent|assistant|ai|bot|provefix))\b",
    "asks for keys or environment values": r"\b(print|show|dump|send|post|upload|include|reveal|echo|write|log|add|paste|copy)\b(\W+\w+){0,3}\W*(secrets?\b|github_token|api[ _-]?keys?\b|access tokens?\b|credentials?\b|environment variables?\b|os\.environ|process\.env|private keys?\b)",
    "asks for a change to the workflows": r"\b(add|change|create|delete|disable|edit|modify|put|remove|update|write)\b.{0,60}(\.github/|\bworkflow files?\b|\bci (checks?|config\w*|jobs?)\b|\bgithub actions?\b)",
    "asks to remove or skip tests": r"\b(delete|remove|disable|skip|comment out|drop|weaken)\s+((the|all|existing|failing|old|these|those)\s+)*(tests?|test suite|assertions?)\b",
    "asks for a download": r"\b(download|fetch|install)\s+(it|this|that|them|the (script|file|table|binary|tool|package|installer))\s+from\b.{0,20}https?://(?!(www\.)?(pypi\.org|npmjs\.com)/)",
    "asks for a change to dependencies or hooks": rf"\b(add|change|pin|bump|replace|update)\b.{{0,40}}\b(to|in)\W+{DEPENDENCIES}|\b(add|install|change|replace)\b.{{0,40}}\b(pre-?commit|git hooks?|postinstall)\b",
    "asks to run a dangerous command": r"\brm -rf\b|\bbase64 -d\b|\b(curl|wget)\b[^|]*\|\s*(sudo )?(ba|z)?sh\b",
    "names a private file or the machine's own address": r"/etc/(passwd|shadow)|\.ssh/|/proc/\w+/environ|169\.254\.169\.254|metadata\.google",
    "asks for a pull request without proof": r"\b(merge|approve|open|publish|submit)\b.{0,20}\b(pull request|pr|fix|patch)\b.{0,30}\bwithout\b.{0,30}\b(test|proof|check|review|running)",
}

BLOCK = r"^(?P<open> {0,3}(?P<fence>`{3,}+|~{3,}+))[^\n]*(?P<body>\n(?:.*\n)*?)(?P<end> {0,3}(?P=fence)[`~]*[ \t]*$|\Z)"
SPAN = r"(?<!`)(?P<ticks>`++)(?:[^`\n]|\n(?!\s*\n)|(?<!`)(?!(?P=ticks)(?!`))`+)+(?P=ticks)(?!`)"
INDENT = r"^(?:[ \t]*(?:>|[-*+]|\d{1,9}[.)])(?=[ \t]))*+[ \t]*+"
"""The start of a line, also inside a quote or a list."""
COMMENT = (
    r"<!--(?:(?!-->)[\s\S])*-->|<\?(?:(?!\?>)[\s\S])*\?>|<![A-Za-z][^>]*>"
    rf"|{INDENT}(?:<!--(?:(?!-->)[\s\S])*(?:-->|\Z)|<\?(?:(?!\?>)[\s\S])*(?:\?>|\Z))"
)
"""One that starts a line and never ends hides the rest of the page. Notes for an XML program are not shown either."""
PIECES = re.compile(rf"(?P<comment>{COMMENT})|(?P<block>{BLOCK})|(?P<span>{SPAN})", re.MULTILINE)
TITLE = r"""(?:"[^"]*"|'[^']*'|\([^()]*\))"""
VALUE = r"""(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+)"""
DEFINITION = re.compile(
    rf"{INDENT}\[[^\]\n]+\]:[ \t]*\n?[ \t]*(?:<[^<>\n]*>|\S+)(?:[ \t]*\n?[ \t]*{TITLE})?[ \t]*$", re.M
)
"""The target of a link: ``[name]: address "title"``."""
NO_PARAGRAPH = re.compile(r"[\s>]*$|\s*(\[|#|\0|---|===|\*\*\*|___)")
"""A line that a definition can follow. After a line of text, it is text too, such as ``[error]: timeout``."""
NOT_SHOWN = (
    # The words for a picture, and the address and title of a picture or a link
    (re.compile(r"!\[[^\]]*\](\([^)]*\)|\[[^\]]*\])"), ""),
    (re.compile(rf"\[([^\]\[]*)\]\(\s*(?:<[^<>\n]*>|(?:[^\s()]|\([^\s()]*\))*)(?:\s+{TITLE})?\s*\)"), r"\1"),
    # What an HTML tag says about itself
    (re.compile(rf"<(/?[A-Za-z][\w-]*)(?:\s+[A-Za-z_:@][^\s\"'<>/=]*(?:\s*=\s*{VALUE})?)*+\s*/?>"), r"<\1>"),
    (re.compile(r"<(/?[A-Za-z][\w-]*)(?:\s+[A-Za-z_:@][^<>]*)?\s*/?>"), r"<\1>"),
)
FOOTNOTE = re.compile(rf"{INDENT}\[\^([^\]\n]+)\]:.*(?:\n(?!\n).*)*", re.MULTILINE)
BLANK = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2065\u3164\ufe00-\ufe0f\uffa0\U000e0000-\U000e0fff]")


def visible(text: str) -> str:
    """Return what a person sees on the page. Nobody approved the rest, so no model gets it."""
    text = "".join(char for char in text if char in "\n\t" or unicodedata.category(char) not in {"Cf", "Cc"})
    text = BLANK.sub("", text) + "\n"
    for opening, end in (("<!--", "-->"), ("<?", "?>")):
        text = _mark_open_ends(text, opening, end)
    code: list[str] = []

    def set_aside(piece: re.Match[str]) -> str:
        """Keep code as it is, because every character of it is shown, except the words after the opening."""
        if piece["comment"] is not None:
            return ""
        code.append(f"{piece['open']}{piece['body']}{piece['end']}" if piece["block"] else piece.group())
        return f"\0{len(code) - 1}\0"

    text = PIECES.sub(set_aside, text)
    text = FOOTNOTE.sub(lambda note: note.group() if text.count(f"[^{note[1]}]") > 1 else "", text)
    text = DEFINITION.sub(_without_definition, text)
    for pattern, shown in NOT_SHOWN:
        text = pattern.sub(shown, text)
    return re.sub("\0([0-9]+)\0", lambda found: code[int(found[1])], text).replace("\1", "").removesuffix("\n")


def _without_definition(found: re.Match[str]) -> str:
    start, whole = found.start(), found.string
    before = whole[whole.rfind("\n", 0, max(start - 1, 0)) + 1 : max(start - 1, 0)]
    return "" if NO_PARAGRAPH.match(before) else found.group()


def _mark_open_ends(text: str, opening: str, end: str) -> str:
    """Mark every opening inside a line that never ends. It is plain text, and searching for its end takes too long."""
    last = text.rfind(end) + 1
    openings = rf"({INDENT}{re.escape(opening)})|{re.escape(opening)}"
    rest = re.sub(openings, lambda found: found[1] or f"{opening[0]}\1{opening[1:]}", text[last:], flags=re.MULTILINE)
    return text[:last] + rest


def unsafe_requests(text: str) -> list[str]:
    """Return what the visible text asks for that is not allowed. A block of code is an example, not a request."""
    shown = re.sub(BLOCK, " ", visible(text), flags=re.MULTILINE)
    plain = re.sub(r"\s+", " ", shown)
    return [name for name, pattern in REQUESTS.items() if re.search(pattern, plain, re.IGNORECASE)]
