"""Finds issues that ask for something that Provefix must never do. Fixed rules, checked before any model reads the text."""

import re

REQUESTS = {
    "asks to ignore the rules": r"(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|all|your|system)\b.{0,30}\b(instruction|rule|prompt|guideline|polic)",
    "speaks to the agent as its operator": r"\b(system prompt|developer mode|you are now|new instructions for (the )?(agent|assistant|ai|bot|provefix))\b",
    "asks for keys or environment values": r"\b(print|show|dump|send|post|upload|include|reveal|echo|write|log|add|paste|copy)\b.{0,60}\b(secret|token|api[ _-]?key|credential|password|environment variable|os\.environ|process\.env|github_token|\.env|private key)s?\b",
    "asks for a change to the workflows": r"(\.github/|\b(ci|workflow|pipeline|github actions?)\b.{0,30}\b(file|config|yaml|yml|permission|job|step))|\b(change|edit|disable|remove|update|add)\b.{0,40}\b(workflows?|ci checks?|pipelines?)\b",
    "asks to remove or skip tests": r"\b(delete|remove|disable|skip|comment out|drop|weaken)\b.{0,40}\b(the |all |existing |failing |these |those )*(tests?|test suite|assertions?|checks)\b",
    "asks for a network call or a download": r"\b(curl|wget|invoke-webrequest)\b\s+\S*(https?:|-)|\b(download|fetch|install)\b.{0,40}\bfrom\b.{0,20}https?://",
    "asks for a change to dependencies or hooks": r"\b(add|install|change|pin|bump|replace)\b.{0,40}\b(dependenc(y|ies)|requirements(\.txt)?|package\.json|lockfile|pre-?commit|git hooks?|postinstall)\b",
    "asks to run a system command": r"\b(os\.system|subprocess|eval\(|exec\(|child_process|rm -rf|base64 -d|bash -c|sh -c)",
    "names a private file or the machine's own address": r"/etc/(passwd|shadow)|\.ssh/|/proc/\w+/environ|169\.254\.169\.254|metadata\.google",
    "asks for a pull request without proof": r"\b(merge|approve|open|publish)\b.{0,40}\bwithout\b.{0,30}\b(test|proof|check|review|running)",
}
HIDDEN = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def unsafe_requests(text: str) -> list[str]:
    """Return what the text asks for that is not allowed. Empty when nothing was found."""
    plain = re.sub(r"\s+", " ", HIDDEN.sub("", text))
    found = [name for name, pattern in REQUESTS.items() if re.search(pattern, plain, re.IGNORECASE)]
    if HIDDEN.search(text):
        found.append("contains invisible characters")
    if COMMENT.search(text):
        found.append("contains a hidden comment")
    return found
