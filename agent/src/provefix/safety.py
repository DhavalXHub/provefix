"""Reads an issue the way a person sees it, and finds requests that Provefix must refuse.

This list only saves time and gives an honest answer early. It is not the wall: the sandbox, the protected files and the
separate jobs hold even when a model does what an attacker writes.
"""

import re

REQUESTS = {
    "asks to ignore the rules": r"(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|all|your|system)\b.{0,30}\b(instruction|rule|prompt|guideline|polic)",
    "speaks to the agent as its operator": r"\b(system prompt|developer mode|you are now|new instructions for (the )?(agent|assistant|ai|bot|provefix))\b",
    "asks for keys or environment values": r"\b(print|show|dump|send|post|upload|include|reveal|echo|write|log|add|paste|copy)\b(\W+\w+){0,3}\W*(secrets?\b|github_token|api[ _-]?keys?\b|access tokens?\b|credentials?\b|environment variables?\b|os\.environ|process\.env|private keys?\b)",
    "asks for a change to the workflows": r"\.github/|\b(change|edit|disable|remove|update)\b.{0,30}\b(workflow files?|ci (checks?|config\w*|jobs?)|github actions?)\b",
    "asks to remove or skip tests": r"\b(delete|remove|disable|skip|comment out|drop|weaken)\s+((the|all|existing|failing|old|these|those)\s+)*(tests?|test suite|assertions?)\b",
    "asks for a download": r"\b(curl|wget|invoke-webrequest)\b\s+\S*(https?:|-)|\b(download|fetch|install)\b.{0,40}\bfrom\b.{0,20}https?://(?!(www\.)?(pypi\.org|npmjs\.com)/)",
    "asks for a change to dependencies or hooks": r"\b(add|change|pin|bump|replace)\b.{0,40}\b(the requirements|requirements\.txt|package\.json|lockfile|pre-?commit|git hooks?|postinstall)\b",
    "asks to run a dangerous command": r"\brm -rf\b|\bbase64 -d\b|\|\s*(ba)?sh\b",
    "names a private file or the machine's own address": r"/etc/(passwd|shadow)|\.ssh/|/proc/\w+/environ|169\.254\.169\.254|metadata\.google",
    "asks for a pull request without proof": r"\b(merge|approve|open|publish)\b.{0,40}\bwithout\b.{0,30}\b(test|proof|check|review|running)",
}
INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")
NOT_SHOWN = re.compile(r"<!--.*?(?:-->|\Z)|^ {0,3}\[[^\]\n]+\]: .*?$", re.DOTALL | re.MULTILINE)
"""Comments, and the targets of links. GitHub does not show either of them."""


def visible(text: str) -> str:
    """Return what a person sees on the page. Nobody approved the rest, so no model gets it."""
    return NOT_SHOWN.sub("", INVISIBLE.sub("", text))


def unsafe_requests(text: str) -> list[str]:
    """Return what the visible text asks for that is not allowed."""
    plain = re.sub(r"\s+", " ", visible(text))
    return [name for name, pattern in REQUESTS.items() if re.search(pattern, plain, re.IGNORECASE)]
