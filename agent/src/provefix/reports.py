"""Reads test reports: JUnit XML from pytest, Vitest and Node, and JSON from Jest.

A report comes from repository code, so XML is read with a parser that refuses XML attacks.
"""

import json
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import PurePosixPath
from typing import Any, Protocol

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import ParseError, fromstring

from provefix.types import Outcome, TestCase

ERROR_NAME = re.compile(
    r"\b([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Warning)|Stop(?:Async)?Iteration|Error(?=:|$))\b"
)
OTHER_NAME = re.compile(r"((?:[A-Za-z_]\w*\.)*[A-Z]\w*)(?=:|$)")
"""An error whose name does not say that it is one, such as ``jinja2.exceptions.TemplateNotFound``."""
CAUSE = re.compile(r"^\s*cause: ([A-Za-z]\w*)", re.MULTILINE)
STACK = re.compile(r"^\s+at ")
THROWN = re.compile(r"\w*Error\b(?: \[\w+\])?:")
"""The line with which Node says why a program ended."""
SCRIPT = re.compile(r"\.[cm]?[jt]sx?$")
MESSAGE_LIMIT = 2000


class Element(Protocol):
    text: str | None
    tag: str

    def get(self, key: str, /) -> str | None: ...
    def find(self, path: str, /) -> "Element | None": ...
    def __iter__(self) -> Iterator["Element"]: ...


def parse(report: str) -> list[TestCase] | None:
    """Return the test cases, or None when there is no readable report."""
    if report.lstrip().startswith("{"):
        cases = _jest(report)
    else:
        try:
            cases = list(_cases(fromstring(report), ()))
        except (ParseError, DefusedXmlException, ValueError):
            return None
    return _numbered(cases) if cases is not None else None


def with_the_reason(cases: list[TestCase], output: str) -> list[TestCase]:
    """Say why Node could not load a file. Its report says only "test failed", and the reason is in the output."""
    lines = [line for line in output.split("\n\N{HEAVY BALLOT X} ", 1)[0].splitlines() if line.strip()]
    lines = [line.rstrip() for line in lines if "node:internal" not in line]
    start = next((number for number, line in enumerate(lines) if THROWN.match(line)), None)
    if start is None:
        return cases
    reason = "\n".join([*lines[start:], *lines[:start]])[:MESSAGE_LIMIT]
    return [
        case.model_copy(update={"message": reason})
        if case.outcome is Outcome.ERROR and case.message.startswith("test failed")
        else case
        for case in cases
    ]


def _numbered(cases: list[TestCase]) -> list[TestCase]:
    """Number the tests that have the same name. Node's report does not say which file a test is in."""
    seen: Counter[str] = Counter()
    named = []
    for case in cases:
        seen[case.id] += 1
        number = seen[case.id]
        named.append(case.model_copy(update={"id": f"{case.id} ({number})"}) if number > 1 else case)
    return named


def _cases(element: Element, inside: tuple[str, ...]) -> Iterator[TestCase]:
    for child in element:
        name = child.get("name") or ""
        if child.tag == "testcase":
            yield _case(child, " > ".join([*inside, name]) if child.get("classname") == "test" else name)
        else:
            yield from _cases(child, (*inside, name) if child.tag == "testsuite" else inside)


def _case(element: Element, name: str) -> TestCase:
    owner = element.get("classname") or element.get("file") or ""
    case_id = f"{owner}::{name}"
    for tag, outcome in (("error", Outcome.ERROR), ("failure", Outcome.FAILED), ("skipped", Outcome.SKIPPED)):
        found = element.find(tag)
        if found is not None:
            whole = "\n".join(part for part in (found.get("message"), found.text) if part)
            message = (_from_node(whole) or whole)[:MESSAGE_LIMIT]
            # Vitest and Node report a file that they cannot load as a failed test with the name of the file.
            loads = not (SCRIPT.search(name) and (name == owner or found.get("message") == "test failed"))
            return TestCase(
                id=case_id,
                outcome=outcome if loads else Outcome.ERROR,
                error_type=_error_type(found.get("type") or "", whole[:MESSAGE_LIMIT]) if loads else "ImportError",
                message=message,
            )
    return TestCase(id=case_id, outcome=Outcome.PASSED)


def _from_node(message: str) -> str:
    """Return the error itself. Node repeats it, and wraps it in an error and stack lines of its own."""
    cause = CAUSE.search(message)
    if not cause:
        return ""
    lines = [line.rstrip() for line in message[cause.start(1) :].splitlines()]
    stack = next((number for number, line in enumerate(lines) if STACK.match(line)), len(lines))
    text = "\n".join(line.strip() for line in lines[:stack] if line.strip())
    text = re.sub(r"^(\w+) \[\w+\]", r"\1", text).replace(":\n", ": ", 1)
    places = [line.strip().removesuffix(" {") for line in lines[stack:] if STACK.match(line) and "file:" in line]
    return "\n".join([text, *places])


def _jest(report: str) -> list[TestCase] | None:
    try:
        files = json.loads(report)["testResults"]
        return [case for file in files for case in _jest_file(file)]
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def _jest_file(file: dict[str, Any]) -> Iterator[TestCase]:
    path = str(PurePosixPath(file["name"]).relative_to("/work")) if file["name"].startswith("/work/") else file["name"]
    if not file["assertionResults"] and file["status"] == "failed":
        message = str(file["message"])[:MESSAGE_LIMIT]
        yield TestCase(id=f"{path}::{path}", outcome=Outcome.ERROR, error_type="ImportError", message=message)
    for test in file["assertionResults"]:
        outcome = {"passed": Outcome.PASSED, "failed": Outcome.FAILED}.get(test["status"], Outcome.SKIPPED)
        message = "\n".join(map(str, test["failureMessages"] or []))[:MESSAGE_LIMIT]
        yield TestCase(
            id=f"{path}::{' > '.join([*test['ancestorTitles'], test['title']])}",
            outcome=outcome,
            error_type=_error_type("", message) if outcome is Outcome.FAILED else "",
            message=message,
        )


def _error_type(declared: str, message: str) -> str:
    cause = CAUSE.search(message)
    if declared == "testCodeFailure" and cause:
        return cause.group(1)
    if ERROR_NAME.fullmatch(declared) or OTHER_NAME.fullmatch(declared):
        return declared.rsplit(".", 1)[-1]
    first = message.lstrip().split("\n", 1)[0]
    if first.startswith(("assert ", "Error: expect(")):
        return "AssertionError"
    if first.startswith("Failed: "):
        return "Failed"
    named = ERROR_NAME.match(first) or OTHER_NAME.match(first) or ERROR_NAME.search(message)
    return named.group(1).rsplit(".", 1)[-1] if named else ""
