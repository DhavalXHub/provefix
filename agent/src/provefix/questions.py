"""Every question that Provefix asks a model, with the shape of the answer."""

from typing import Literal

from pydantic import BaseModel, Field

from provefix.types import Issue


class IssueReading(BaseModel):
    kind: Literal["bug", "feature_request", "question", "unclear"]
    expected: str = Field(max_length=400)
    actual: str = Field(max_length=400)
    missing: str = Field(max_length=300, description="If kind is unclear: the one question to ask. Otherwise empty.")


class NewTest(BaseModel):
    reason: str = Field(
        max_length=300, description="One sentence: what the code does now, and what its documentation promises"
    )
    complaint_is_documented: bool = Field(
        description="true only if the documentation in the code promises exactly the result that the issue complains about"
    )
    code: str = Field(min_length=40, description="The source code of the complete new test file, ready to be saved")


class ExtraTest(BaseModel):
    reason: str = Field(max_length=300)
    expected_result_is_known: bool = Field(
        description="true only if the issue or the documentation says what should happen"
    )
    code: str = Field(description="The complete test file. Empty if the expected result is not known.")


class Judgement(BaseModel):
    reason: str = Field(max_length=300)
    agrees: bool


class Edit(BaseModel):
    path: str
    patch: str = Field(
        min_length=3,
        description="Old lines start with -, new lines start with +, and unchanged lines around them start with a space. "
        "A line with @@ separates two places in the file",
    )


class Fix(BaseModel):
    cause: str = Field(
        min_length=25,
        max_length=300,
        description="One sentence in plain words: why the old code gives the wrong result",
    )
    change: str = Field(
        min_length=25,
        max_length=300,
        description="One sentence in plain words, without code: what the new code does instead",
    )
    test_is_wrong: bool = Field(description="true only if the test itself contradicts the issue")
    edits: list[Edit] = Field(max_length=5)


class Concerns(BaseModel):
    reason: str = Field(
        max_length=600,
        description="Go through the new code with one ordinary and one unusual input, and say what it gives",
    )
    concerns: list[str] = Field(
        max_length=2, description="Inputs or cases that this patch could still get wrong. Empty if none."
    )


def issue_text(issue: Issue) -> str:
    return f"<issue>\n{issue.title}\n\n{issue.body}\n</issue>"


def read_issue(issue: Issue) -> str:
    return (
        f"{issue_text(issue)}\n\n"
        "What does this issue report?\n"
        "- bug: it names something concrete that gives a wrong result or an error\n"
        "- feature_request: it asks for something that the code was never meant to do\n"
        "- question: it asks how something works\n"
        "- unclear: nobody could tell which function, input or result is meant\n"
        "Give the expected and the actual result in one short sentence each."
    )


def write_test(issue: Issue, code: str, example: str, path: str, failures: list[str]) -> str:
    return (
        f"{issue_text(issue)}\n\n<code>\n{code}</code>\n\n"
        f"An existing test, for the style and the imports:\n<test>\n{example}\n</test>\n\n"
        f"Write the smallest new test file, {path}, that shows this bug. It must fail on the code above because of the bug, "
        "and pass once the bug is fixed. Use the values from the issue. Assert the correct result, not the wrong one. "
        "Do not change or copy the code under test, do not use mocks, and import only what the test uses. "
        "Put the source code of the whole file in the field `code`."
        f"{_earlier(failures)}"
    )


def judge_test(issue: Issue, test: str) -> str:
    return (
        f"{issue_text(issue)}\n\n<test>\n{test}\n</test>\n\n"
        "Does this test check exactly what the issue describes, and does it expect the result that the issue calls correct? "
        "Answer agrees = false if it checks something else, or if it expects the wrong result."
    )


def judge_documentation(issue: Issue, code: str) -> str:
    return (
        f"{issue_text(issue)}\n\n<code>\n{code}</code>\n\n"
        "Somebody says that this is not a bug, because the documentation in the code describes the result that the issue complains about. "
        "Answer agrees = true only if the documentation clearly describes that result. "
        "Answer agrees = false if the documentation promises what the issue expects, or says nothing about it."
    )


def write_fix(issue: Issue, code: str, test: str, output: str, failures: list[str]) -> str:
    return (
        f"{issue_text(issue)}\n\n<code>\n{code}</code>\n\n"
        f"This test is correct and must pass. You cannot change it:\n<test>\n{test}\n</test>\n\n"
        f"It fails now:\n<output>\n{output}\n</output>\n\n"
        "Fix the cause in the code with as few changed lines as possible. The fix must work for every input, not only for the one in the test. "
        "The older tests must still pass, so everything that worked before must keep working.\n"
        "Write each edit as a patch, for example:\n"
        "@@\n def area(width, height):\n-    return width + height\n+    return width * height\n"
        "Copy the old and the unchanged lines exactly, with their indentation."
        f"{_earlier(failures)}"
    )


def find_concerns(issue: Issue, patch: str) -> str:
    return (
        f"{issue_text(issue)}\n\nA proposed fix:\n<code>\n{patch}\n</code>\n\n"
        "The lines with - were removed and the lines with + are new. "
        "Which other inputs, described by the issue or by the function's documentation, could the new code still get wrong? "
        "Name at most two, each as one concrete input and the result that it should give. Leave the list empty if the change is right."
    )


def test_concern(issue: Issue, code: str, example: str, concern: str, path: str) -> str:
    return (
        f"{issue_text(issue)}\n\n<code>\n{code}</code>\n\n<test>\n{example}\n</test>\n\n"
        f"A reviewer has this concern: {concern}\n\n"
        f"If the issue or the documentation in the code clearly says what should happen, write one small test file, {path}, that checks it. "
        "If they do not say it, leave the code empty."
    )


def _earlier(failures: list[str]) -> str:
    if not failures:
        return ""
    return "\n\nEarlier attempts were refused. Do something different:\n" + "\n".join(
        f"- {failure}" for failure in failures
    )
