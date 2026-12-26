"""Answers in plain text are read by fixed rules. These are forms that real models used."""

import pytest

from provefix.questions import ExtraTest, Fix, NotReadable, TestFile

WHY = "Cause: The rest of the division is lost.\nChange: The first shares get one cent more.\n"
PATCH = "```diff\n@@\n-old\n+new\n```\n"


def test_the_longest_block_is_the_test_file() -> None:
    answer = (
        "First:\n```bash\npytest\n```\nThen:\n```python\nimport shop\n\n\ndef test_x():\n    assert shop\n```\nDone."
    )
    assert TestFile.read(answer).code == "import shop\n\n\ndef test_x():\n    assert shop\n"
    with pytest.raises(NotReadable, match="whole test file"):
        TestFile.read("The test file is ready to be used.")


@pytest.mark.parametrize(
    "answer",
    [
        f"{WHY}File: src/shop.py\n{PATCH}",
        f"**Cause:** The rest of the division is lost.\n**Change:** The first shares get one cent more.\n**File:** `src/shop.py`\n{PATCH}",
        f"{WHY}{PATCH.replace('@@', '--- a/src/shop.py' + chr(10) + '+++ b/src/shop.py' + chr(10) + '@@')}",
    ],
    ids=["as asked", "with bold labels", "with the name in the patch"],
)
def test_a_fix_in_several_forms(answer: str) -> None:
    fix = Fix.read(answer)
    assert fix.cause == "The rest of the division is lost."
    assert [edit.path for edit in fix.edits] == ["src/shop.py"] and "+new" in fix.edits[0].patch
    assert fix.wrong_test == ""


def test_each_patch_gets_the_name_above_it() -> None:
    fix = Fix.read(f"{WHY}File: a.py\n{PATCH}File: b.py\n{PATCH}")
    assert [edit.path for edit in fix.edits] == ["a.py", "b.py"]


def test_a_fix_that_is_not_complete() -> None:
    with pytest.raises(NotReadable, match="as a patch"):
        Fix.read(WHY)
    with pytest.raises(NotReadable, match="full sentence"):
        Fix.read(f"Cause: bug\nChange: fixed\nFile: a.py\n{PATCH}")


def test_a_wrong_test_needs_a_reason() -> None:
    assert Fix.read("Wrong test: The issue expects 3, not 4.").wrong_test == "The issue expects 3, not 4."
    assert Fix.read(f"{WHY}Wrong test: no\nFile: a.py\n{PATCH}").wrong_test == ""


def test_no_extra_test_when_the_result_is_not_known() -> None:
    assert ExtraTest.read("unknown").code == ""


def test_bold_words_lose_their_stars_and_code_keeps_them() -> None:
    text = WHY.replace("of the division is lost.", "is **always lost**, also for 2 ** 3 ** 2") + "File: a.py\n" + PATCH
    assert Fix.read(text).cause == "The rest is always lost, also for 2 ** 3 ** 2"
