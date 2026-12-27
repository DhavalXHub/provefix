"""How a repository is installed and tested. These layouts come from real repositories."""

from pathlib import Path

import pytest

from provefix.code import source_files
from provefix.pipeline import _example
from provefix.project import Project, detect
from provefix.types import Stopped


def project(folder: Path, files: dict[str, str]) -> Project:
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text, encoding="utf-8", newline="\n")
    return detect(folder, source_files(folder))


TESTS = {"tests/test_a.py": "def test_a():\n    assert True\n"}


def test_groups_extras_and_requirement_files(tmp_path: Path) -> None:
    config = (
        '[project]\nname = "a"\nversion = "1"\nrequires-python = ">=3.10,<3.12"\noptional-dependencies.test = ["pytest-cov"]\n'
        '[dependency-groups]\ndev = ["pytest-asyncio"]\ndocs = ["mkdocs"]\n'
    )
    found = project(tmp_path, {**TESTS, "pyproject.toml": config, "requirements-dev.txt": "", "requirements.txt": ""})
    assert "--python 3.11 /env" in found.install
    assert "pytest -e . -e '.[test]' --group dev -r 'requirements-dev.txt' ||" in found.install
    assert "docs" not in found.install and "'requirements.txt'" not in found.install


def test_the_parts_are_installed_one_by_one_when_all_together_fail(tmp_path: Path) -> None:
    config = '[project]\nname = "a"\nversion = "1"\n[dependency-groups]\ntest = []\ndev = []\n'
    again = project(tmp_path, {**TESTS, "pyproject.toml": config}).install.split("one part after the other")[1]
    assert "pytest -e . ||" in again and "pytest -r pyproject.toml" in again
    assert "--group test || echo" in again and "--group dev || echo" in again


def test_a_folder_of_scripts_uses_its_requirements(tmp_path: Path) -> None:
    found = project(tmp_path, {**TESTS, "requirements.txt": "pyyaml\n"})
    assert "-r 'requirements.txt'" in found.install and "-e ." not in found.install


def test_extras_in_an_old_setup_file(tmp_path: Path) -> None:
    config = "[metadata]\nname = a\n[options.extras_require]\ntests = pytest-mpl\ndocs = sphinx\n"
    found = project(tmp_path, {**TESTS, "setup.cfg": config, "setup.py": "from setuptools import setup\nsetup()\n"})
    assert "-e '.[tests]'" in found.install and "docs" not in found.install


def test_a_python_version_that_does_not_exist_here(tmp_path: Path) -> None:
    with pytest.raises(Stopped, match=r"Python <3\.8"):
        project(tmp_path, {**TESTS, "pyproject.toml": '[project]\nname = "a"\nrequires-python = "<3.8"\n'})


def test_a_project_with_two_test_runners(tmp_path: Path) -> None:
    """The library has tests for Vitest in a package of its own, and only Node is known at the top."""
    files = {
        "package.json": '{"devDependencies": {"typescript": "5.9.3"}}',
        "pipeline/build.mjs": "export const build = 1;\n",
        "pipeline/build.test.mjs": "import test from 'node:test';\n// longer than the other test\n",
        "src/test/a.test.ts": "import { it } from 'vitest';\n",
        "src/test/b.test.ts": "import { it } from 'vitest';\n",
    }
    found = project(tmp_path, files)
    assert found.test.startswith("node --test")
    assert (found.language, found.new_test) == ("javascript", "pipeline/issue-{number}.test.mjs")
    assert _example(files, ["pipeline/build.mjs"], found.own_test) == files["pipeline/build.test.mjs"]
    assert _example(files, ["src/a.ts"], found.own_test) == files["pipeline/build.test.mjs"]
