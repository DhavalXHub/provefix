"""Every question that Provefix asks a model, with the shape of the answer."""

import re
from dataclasses import dataclass
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field

from provefix.safety import visible
from provefix.types import Issue

ISSUE_LIMIT = 8000
BOLD = re.compile(r"\*\*(\w(?:[^*]*\w)?)\*\*")


class IssueReading(BaseModel):
    kind: Literal["bug", "feature_request", "question", "unclear"]
    expected: str = Field(max_length=400)
    actual: str = Field(max_length=400)
    missing: str = Field(max_length=300, description="If kind is unclear: the one question to ask. Otherwise empty.")


class Documentation(BaseModel):
    sentence: str = Field(
        max_length=400,
        description="The sentence from the documentation in the code that decides it, copied exactly. Empty if no sentence does",
    )
    describes: Literal["expected_result", "reported_result", "neither"]


class Promise(BaseModel):
    reason: str = Field(max_length=600)
    describes: Literal["expected_result", "reported_result", "neither"]


class Judgement(BaseModel):
    reason: str = Field(max_length=600)
    """With 300 characters, most reasons ended in the middle, and at least one answer was then the opposite of its reason."""
    agrees: bool


class Concerns(BaseModel):
    reason: str = Field(
        max_length=900,
        description="Go through the new code with one ordinary and one unusual input, and say what it gives",
    )
    concerns: list[Annotated[str, Field(max_length=300)]] = Field(
        max_length=2, description="Inputs or cases that this patch could still get wrong. Empty if none."
    )


@dataclass(frozen=True)
class Attempt:
    """An answer that was refused, for the next question."""

    answer: str
    why: str


class NotReadable(ValueError):
    """The answer does not have the form that was asked for. The message tells the model what is missing."""


class PlainAnswer(BaseModel):
    """An answer in plain text. Models write better code in a fenced block than inside a JSON string."""

    @classmethod
    def read(cls, text: str) -> Self:
        raise NotImplementedError


class TestFile(PlainAnswer):
    __test__ = False  # pytest collects classes with such a name

    code: str

    @classmethod
    def read(cls, text: str) -> Self:
        blocks = [block for _, block in _fenced(text)]
        if not blocks:
            raise NotReadable("Write the whole test file in one block between ``` and ```.")
        return cls(code=max(blocks, key=len))


class ExtraTest(PlainAnswer):
    code: str
    """Empty if neither the issue nor the documentation says what should happen."""

    @classmethod
    def read(cls, text: str) -> Self:
        return cls(code=max((block for _, block in _fenced(text)), key=len, default=""))


class Edit(BaseModel):
    path: str
    patch: str


class Fix(PlainAnswer):
    cause: str
    change: str
    wrong_test: str = ""
    """Why the test contradicts the issue, if the writer says so."""
    edits: list[Edit]

    @classmethod
    def read(cls, text: str) -> Self:
        edits = [Edit(path=_path_before(text[:start], patch), patch=patch) for start, patch in _fenced(text)][:5]
        cause, change, wrong_test = (_line(text, label) for label in ("Cause", "Change", "Wrong test"))
        if wrong_test.lower().rstrip(".") in {"no", "none", "n/a", "false"}:
            wrong_test = ""
        if not edits and not wrong_test:
            raise NotReadable("Write the change as a patch between ```diff and ```, with the line File: above it.")
        if edits and (len(cause) < 20 or len(change) < 20):
            raise NotReadable(
                "Start with the lines Cause: and Change:, each with one full sentence. Then give the patch."
            )
        return cls(cause=cause, change=change, wrong_test=wrong_test, edits=edits)


def _fenced(text: str) -> list[tuple[int, str]]:
    """Return every fenced block, and where it starts."""
    return [(match.start(), match.group(1)) for match in re.finditer(r"^```[^\n`]*\n(.*?)^```", text, re.M | re.S)]


def _line(text: str, label: str) -> str:
    found = re.search(rf"^[*#\s-]*{label}[*\s]*:[*\s]*(\S.*)$", text, re.M | re.I)
    return BOLD.sub(r"\1", found.group(1).strip()).rstrip("*")[:300] if found else ""


def _path_before(before: str, patch: str) -> str:
    """Return the file name from the last ``File:`` line above the patch, or from the patch itself."""
    named = re.findall(r"^[*#\s-]*File[*\s]*:[*\s]*`?([^`*\s]+)", before, re.M | re.I)
    inside = re.findall(r"^\+\+\+ (?:b/)?(\S+)", patch, re.M)
    return str((named[-1:] or inside[:1] or [""])[0])


EXAMPLES = {
    "python": ("src/example.py", " def area(width, height):\n-    return width + height\n+    return width * height"),
    "javascript": (
        "src/example.js",
        " export function area(width, height) {\n-  return width + height;\n+  return width * height;",
    ),
}


def fix_form(language: str) -> str:
    path, example = EXAMPLES["python" if language == "python" else "javascript"]
    return f"""Answer in this form:
Cause: one sentence in plain words that says why the old code gives the wrong result
Change: one sentence in plain words, without code, that says what the new code does instead
File: {path}
```diff
@@
{example}
```
Copy the old and the unchanged lines exactly, with their indentation. Repeat File: and the block for another file."""


def issue_text(issue: Issue) -> str:
    """Return the issue for a question. GitHub allows 65,000 characters, which is more than a small model can read."""
    body = visible(issue.body)
    if len(body) > ISSUE_LIMIT:
        body = (
            f"{body[: ISSUE_LIMIT * 3 // 4]}\n[The middle of this long issue is left out]\n{body[-ISSUE_LIMIT // 4 :]}"
        )
    return f"<issue>\n{visible(issue.title)}\n\n{body}\n</issue>"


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


def write_test(issue: Issue, language: str, code: str, example: str, path: str, attempts: list[Attempt]) -> str:
    return (
        f"{issue_text(issue)}\n\n<code>\n{code}</code>\n\n"
        f"An existing test, for the style and the imports:\n<test>\n{example}\n</test>\n\n"
        f"Write the smallest new test file, {path}, that shows this bug. It must fail on the code above because of the bug, "
        "and pass once the bug is fixed. Use the values from the issue. Assert the correct result, not the wrong one. "
        "Do not change or copy the code under test, do not use mocks, and import only what the test uses.\n"
        f"Answer with the whole file in one block that starts with ```{language} and ends with ```."
        f"{_earlier(attempts)}"
    )


def judge_test(issue: Issue, test: str) -> str:
    return (
        f"{issue_text(issue)}\n\n<test>\n{test}\n</test>\n\n"
        "Does this test check exactly what the issue describes, and does it expect the result that the issue calls correct? "
        "Answer agrees = false if it checks something else, or if it expects the wrong result. "
        "Give the reason in one or two short sentences."
    )


def compare_with_documentation(issue: Issue, code: str, expected: str, reported: str) -> str:
    return (
        f"{issue_text(issue)}\n\n<code>\n{code}</code>\n\n"
        f"The issue expects this: {expected}\nThe issue reports this: {reported}\n\n"
        "Read the docstrings and comments in the code. Which result do they call right?\n"
        "- expected_result: they promise what the issue expects\n"
        "- reported_result: they promise exactly what the issue reports, so the code works as intended\n"
        "- neither: they do not settle it"
    )


def read_the_promise(sentence: str, expected: str, reported: str) -> str:
    """Ask about one sentence only. A model that also had to find the sentence filled that field with anything."""
    return (
        f"The documentation of a program says this:\n<code>\n{sentence}\n</code>\n\n"
        "Somebody complains about the program.\n"
        f"<issue>\nExpected: {expected}\nReported: {reported}\n</issue>\n\n"
        "Which result follows from the documentation?\n"
        "- expected_result: the documentation promises the expected result, so the program is wrong\n"
        "- reported_result: the documentation promises the reported result, so the program works as intended\n"
        "- neither: the documentation does not settle it\n"
        "Give the reason in one or two short sentences."
    )


def not_a_promise(sentence: str) -> str:
    return (
        f'You answered with the sentence "{sentence}". No docstring and no comment says that. '
        "Copy one whole sentence from a docstring or a comment, word for word. If there is none, answer neither."
    )


def write_fix(issue: Issue, language: str, code: str, test: str, output: str, attempts: list[Attempt]) -> str:
    return (
        f"{issue_text(issue)}\n\n<code>\n{code}</code>\n\n"
        f"This test is correct and must pass. You cannot change it:\n<test>\n{test}\n</test>\n\n"
        f"It fails now:\n<output>\n{output}\n</output>\n\n"
        "Fix the cause in the code with as few changed lines as possible. The fix must work for every input, not only for the one in the test. "
        "The older tests must still pass, so everything that worked before must keep working.\n"
        f"{fix_form(language)}\n"
        "Only if the test contradicts the issue: write the line `Wrong test:` with the reason, and no patch."
        f"{_earlier(attempts)}"
    )


def find_concerns(issue: Issue, patch: str, code: str) -> str:
    return (
        f"{issue_text(issue)}\n\nA proposed fix:\n<code>\n{patch}\n</code>\n\n"
        "The lines with - were removed and the lines with + are new. This is the whole code after the change:\n"
        f"<code>\n{code}</code>\n\n"
        "Read every promise in the issue and in the documentation of the code. For which other inputs does the new code still break one of them? "
        "Think of the first and the last step, of zero, of one, and of values that are larger or smaller than the limits. "
        "Name at most two, each as one concrete call and the result that the promise asks for. Leave the list empty if the change is right. "
        "Keep the reason under 100 words."
    )


def test_concern(issue: Issue, language: str, code: str, example: str, concern: str, path: str) -> str:
    return (
        f"{issue_text(issue)}\n\n<code>\n{code}</code>\n\n<test>\n{example}\n</test>\n\n"
        f"A reviewer asks about this case: {concern}\n\n"
        "Take only the input from the reviewer, who can be wrong about the right result. "
        "The right result is the one that the issue or the documentation in the code promises. Their promises hold for every input, also for an unusual one.\n"
        f"Write one small test file, {path}, that makes this call and checks the promise. "
        f"Answer with the whole file in one block that starts with ```{language} and ends with ```. "
        "Only if no promise says anything about this input, answer with the one word unknown."
    )


def _earlier(attempts: list[Attempt]) -> str:
    """List the refused attempts. The reasons come last, because models follow the end of a text best."""
    if not attempts:
        return ""
    listed = "\n\n".join(
        f"Attempt {number}:\n{attempt.answer.strip()}\nIt was refused: {attempt.why}"
        for number, attempt in enumerate(attempts, 1)
    )
    return (
        f"\n\nEarlier attempts were refused.\n\n{listed}\n\n"
        "First work out what the last attempt did wrong. Then give a different answer that does not have this problem."
    )
