"""Reads JUnit XML, the one report format that pytest, Vitest, Jest and Node can all write.

The report comes from repository code, so it is read with a parser that refuses XML attacks.
"""

import re
from typing import Protocol

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import ParseError, fromstring

from provefix.types import Outcome, TestCase

ERROR_NAME = re.compile(r"\b([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Warning)|AssertionError)\b")
MESSAGE_LIMIT = 2000


class Element(Protocol):
    text: str | None

    def get(self, key: str, /) -> str | None: ...
    def find(self, path: str, /) -> "Element | None": ...


def parse(xml: str) -> list[TestCase] | None:
    """Return the test cases, or None when there is no readable report."""
    try:
        root = fromstring(xml)
    except (ParseError, DefusedXmlException, ValueError):
        return None
    return [_case(element) for element in root.iter("testcase")]


def _case(element: Element) -> TestCase:
    owner = element.get("classname") or element.get("file") or ""
    case_id = f"{owner}::{element.get('name') or ''}"
    for tag, outcome in (("error", Outcome.ERROR), ("failure", Outcome.FAILED), ("skipped", Outcome.SKIPPED)):
        found = element.find(tag)
        if found is not None:
            message = "\n".join(part for part in (found.get("message"), found.text) if part)[:MESSAGE_LIMIT]
            return TestCase(id=case_id, outcome=outcome, error_type=_error_type(found, message), message=message)
    return TestCase(id=case_id, outcome=Outcome.PASSED)


def _error_type(element: Element, message: str) -> str:
    declared = element.get("type") or ""
    if ERROR_NAME.fullmatch(declared):
        return declared.rsplit(".", 1)[-1]
    first = message.lstrip().split("\n", 1)[0]
    if first.startswith("assert "):
        return "AssertionError"
    named = ERROR_NAME.search(message)
    return named.group(1).rsplit(".", 1)[-1] if named else ""
