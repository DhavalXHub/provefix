import pytest

from provefix.edits import BadEdit, apply, diff
from provefix.questions import Edit

WEIGHT = '''"""Reads weights."""

GRAMS = {"g": 1, "kg": 1000}


def parse(text):
    number, unit = text.split()
    if unit not in GRAMS:
        raise ValueError(unit)
    return float(number) * GRAMS[unit]


def show(text):
    if text:
        return text
    return ""
'''


def change(patch: str, path: str = "weight.py") -> str:
    return apply([Edit(path=path, patch=patch)], {"weight.py": WEIGHT}, ["weight.py"])["weight.py"]


NEW = WEIGHT.replace("    number, unit = text.split()\n", "    number, unit = cut(text)\n")


@pytest.mark.parametrize(
    "patch",
    [
        "-    number, unit = text.split()\n+    number, unit = cut(text)",
        "@@\n def parse(text):\n-    number, unit = text.split()\n+    number, unit = cut(text)\n     if unit not in GRAMS:",
        "*** Begin Patch\n*** Update File: weight.py\n@@ def parse\n-    number, unit = text.split()\n+    number, unit = cut(text)\n*** End Patch",
        "--- a/weight.py\n+++ b/weight.py\n@@ -6,3 +6,3 @@\n-    number, unit = text.split()\n+    number, unit = cut(text)\n",
        "def parse(text):\n-    number, unit = text.split()\n+    number, unit = cut(text)",
        "-number, unit = text.split()\n+number, unit = cut(text)",
        "-    number, unit = text.split()\n+    number, unit = cut(text)\n    if unit not in GRAMS:\n        raise ValueError(unit)",
    ],
    ids=[
        "lines only",
        "with context",
        "codex style",
        "git style",
        "context without a space",
        "without indentation",
        "unchanged lines without their mark",
    ],
)
def test_one_change_in_every_style_that_models_write(patch: str) -> None:
    assert change(patch) == NEW


def test_missing_indentation_is_added_to_every_new_line() -> None:
    new = change("-if text:\n-    return text\n+if text:\n+    if text.strip():\n+        return text.strip()")
    assert "    if text:\n        if text.strip():\n            return text.strip()\n    return" in new


def test_only_new_lines_between_unchanged_lines_without_their_mark() -> None:
    new = change(
        "def parse(text):\n    number, unit = text.split()\n+    unit = unit.lower()\n    if unit not in GRAMS:"
    )
    assert "text.split()\n    unit = unit.lower()\n    if unit" in new
    both = change("    number, unit = text.split()\n+    unit = unit.lower()\n    if unit not in GRAMS:")
    assert both == new


def test_two_places_and_a_new_import() -> None:
    new = change("@@\n+import re\n@@\n-    number, unit = text.split()\n+    number, unit = re.split(' ', text)")
    assert new.startswith('"""Reads weights."""\nimport re\n') and "re.split(" in new


def test_an_import_goes_before_the_first_import_and_after_future() -> None:
    old = "from __future__ import annotations\nimport os\n\nprint(os.sep)\n"
    new = apply([Edit(path="a.py", patch="+import re\n")], {"a.py": old}, ["a.py"])
    assert new["a.py"].split("\n")[:3] == ["from __future__ import annotations", "import re", "import os"]


@pytest.mark.parametrize(
    ("patch", "why"),
    [
        ("-    number = text\n+    number = 1", "do not appear in the file"),
        ("-        return text\n+        return 1\n@@\n-)\n+(", "do not appear in the file"),
        ("+    x = 1", "only adds lines"),
        (" def parse(text):\n", "changes nothing"),
        ("-    number, unit = text.split()\n+  number, unit = text.split()", "syntax error after the edit: line"),
        ("-    number, unit = text.split()\n+    number, unit = text.split(", "syntax error after the edit: line"),
    ],
)
def test_a_patch_that_does_not_fit_says_why(patch: str, why: str) -> None:
    with pytest.raises(BadEdit, match=why):
        change(patch)


def test_empty_lines_do_not_have_to_match() -> None:
    patch = (
        ' GRAMS = {"g": 1, "kg": 1000}\n \n def parse(text):\n'
        "-    number, unit = text.split()\n+    number, unit = cut(text)\n     if unit not in GRAMS:"
    )
    assert change(patch) == NEW
    assert (
        change(" def show(text):\n+\n+    # empty texts stay empty\n     if text:").count("\n\n")
        == WEIGHT.count("\n\n") + 1
    )
    shorter = change('-GRAMS = {"g": 1, "kg": 1000}\n-\n-\n+GRAMS = {}\n def parse(text):')
    assert "\n\nGRAMS = {}\ndef parse(text):" in shorter


def test_lines_that_appear_twice_need_more_context() -> None:
    twice = {"a.py": "x = 1\ny = 2\nx = 1\n"}
    with pytest.raises(BadEdit, match="appear 2 times"):
        apply([Edit(path="a.py", patch="-x = 1\n+x = 3")], twice, ["a.py"])
    assert (
        apply([Edit(path="a.py", patch=" y = 2\n-x = 1\n+x = 3")], twice, ["a.py"])["a.py"] == "x = 1\ny = 2\nx = 3\n"
    )


def test_only_the_shown_files_can_change() -> None:
    with pytest.raises(BadEdit, match="not one of the files"):
        change("+x = 1", "../other.py")


def test_the_diff_of_a_file_without_a_last_line_end() -> None:
    assert diff({"a": "x"}, {"a": "y"}).endswith("-x\n\\ No newline at end of file\n+y\n\\ No newline at end of file\n")
