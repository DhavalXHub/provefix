"""Reports that the real test runners wrote, shortened. A file that cannot load must never look like a failing test."""

import json

from provefix.reports import parse, with_the_reason
from provefix.types import Outcome, TestCase

VITEST = """<testsuites name="vitest tests"><testsuite name="test/a.test.ts">
<testcase classname="test/a.test.ts" name="sortedValues &gt; sorts"></testcase>
<testcase classname="test/a.test.ts" name="sorts by size">
<failure message="expected [ 100, 20, 5 ] to deeply equal [ 5, 20, 100 ]" type="AssertionError">AssertionError: expected</failure></testcase>
</testsuite><testsuite name="test/load.test.ts"><testcase classname="test/load.test.ts" name="test/load.test.ts">
<failure message="Cannot find module" type="Error">Serialized Error: { code: 'ERR_MODULE_NOT_FOUND' }</failure></testcase></testsuite></testsuites>"""

NODE = """<testsuites><testcase name="sorts by name" classname="test"/>
<testsuite name="parseStop"><testcase name="keeps zero" classname="test" failure="not equal">
<failure type="testCodeFailure" message="Expected values to be strictly equal:null !== 0">
Error [ERR_TEST_FAILURE]: Expected values to be strictly equal
  failureType: 'testCodeFailure',
  cause: AssertionError [ERR_ASSERTION]: Expected values to be strictly equal:

  null !== 0

      at TestContext.&lt;anonymous&gt; (file:///work/test/stops.test.js:8:12)
      at Test.run (node:internal/test_runner/test:1047:25)
      at Array.map (&lt;anonymous&gt;) {
    generatedMessage: true,
    code: 'ERR_ASSERTION'</failure></testcase>
<testcase name="throws" classname="test"><failure type="testCodeFailure" message="Cannot read properties of undefined">
Error [ERR_TEST_FAILURE]: Cannot read properties of undefined
  cause: TypeError [Error]: Cannot read properties of undefined</failure></testcase></testsuite>
<testcase name="test/load.test.js" classname="test" failure="test failed">
<failure type="testCodeFailure" message="test failed">[Error: test failed]</failure></testcase></testsuites>"""

JEST = json.dumps({"testResults": [
    {"name": "/work/test/a.test.js", "status": "failed", "message": "", "assertionResults": [
        {"ancestorTitles": ["isOverdue"], "title": "a week later", "status": "passed", "failureMessages": []},
        {"ancestorTitles": [], "title": "on the day", "status": "failed", "failureMessages": ["Error: expect(received).toBe(expected)\n\nExpected: false"]},
        {"ancestorTitles": [], "title": "throws", "status": "failed", "failureMessages": ["TypeError: Cannot read properties"]},
        {"ancestorTitles": [], "title": "later", "status": "pending", "failureMessages": []},
    ]},
    {"name": "/work/test/load.test.js", "status": "failed", "message": "Cannot find module", "assertionResults": []},
]})  # fmt: skip


def seen(report: str) -> dict[str, tuple[Outcome, str]]:
    cases: list[TestCase] | None = parse(report)
    assert cases is not None
    return {case.id: (case.outcome, case.error_type) for case in cases}


def test_vitest() -> None:
    assert seen(VITEST) == {
        "test/a.test.ts::sortedValues > sorts": (Outcome.PASSED, ""),
        "test/a.test.ts::sorts by size": (Outcome.FAILED, "AssertionError"),
        "test/load.test.ts::test/load.test.ts": (Outcome.ERROR, "ImportError"),
    }


def test_nodes_own_runner() -> None:
    assert seen(NODE) == {
        "test::sorts by name": (Outcome.PASSED, ""),
        "test::parseStop > keeps zero": (Outcome.FAILED, "AssertionError"),
        "test::parseStop > throws": (Outcome.FAILED, "TypeError"),
        "test::test/load.test.js": (Outcome.ERROR, "ImportError"),
    }
    first = next(case.message for case in parse(NODE) or [] if case.error_type == "AssertionError").splitlines()
    assert first == [
        "AssertionError: Expected values to be strictly equal: null !== 0",
        "at TestContext.<anonymous> (file:///work/test/stops.test.js:8:12)",
    ]


def test_why_node_could_not_load_a_file_is_taken_from_the_output() -> None:
    output = """node:internal/modules/esm/resolve:272
    throw new ERR_MODULE_NOT_FOUND(
          ^

Error [ERR_MODULE_NOT_FOUND]: Cannot find module '/work/src/shop.js' imported from /work/test/load.test.js
    at finalizeResolution (node:internal/modules/esm/resolve:272:11)
\N{HEAVY BALLOT X} test/load.test.js (49.3ms)
"""
    cases = {case.id: case for case in with_the_reason(parse(NODE) or [], output)}
    broken = cases["test::test/load.test.js"]
    assert broken.message.splitlines()[0] == (
        "Error [ERR_MODULE_NOT_FOUND]: Cannot find module '/work/src/shop.js' imported from /work/test/load.test.js"
    )
    assert (broken.outcome, broken.error_type) == (Outcome.ERROR, "ImportError")
    assert [case for case in parse(NODE) or [] if case.outcome is not Outcome.ERROR] == [
        case for case in cases.values() if case.outcome is not Outcome.ERROR
    ]


def test_an_output_without_a_reason_changes_nothing() -> None:
    assert with_the_reason(parse(NODE) or [], "\N{HEAVY BALLOT X} test/load.test.js (49.3ms)\n") == parse(NODE)


def test_jest() -> None:
    assert seen(JEST) == {
        "test/a.test.js::isOverdue > a week later": (Outcome.PASSED, ""),
        "test/a.test.js::on the day": (Outcome.FAILED, "AssertionError"),
        "test/a.test.js::throws": (Outcome.FAILED, "TypeError"),
        "test/a.test.js::later": (Outcome.SKIPPED, ""),
        "test/load.test.js::test/load.test.js": (Outcome.ERROR, "ImportError"),
    }


def test_two_tests_with_one_name_are_both_kept() -> None:
    twice = '<testsuites><testcase name="a" classname="test"/><testcase name="a" classname="test"><failure message="x"/></testcase><testcase name="a" classname="test"/></testsuites>'
    assert seen(twice) == {
        "test::a": (Outcome.PASSED, ""),
        "test::a (2)": (Outcome.FAILED, ""),
        "test::a (3)": (Outcome.PASSED, ""),
    }


def test_what_is_not_a_report() -> None:
    assert (
        parse("") is None and parse("{}") is None and parse('{"testResults": 3}') is None and parse("not xml") is None
    )
