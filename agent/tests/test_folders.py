"""A repository can hold several projects. Provefix then works in one folder and changes nothing outside it."""

import argparse
import subprocess
from pathlib import Path

import pytest

from provefix.cli import _project_folder
from provefix.git import apply_patch, git, recent_files
from provefix.types import Stopped

PATCH = "diff --git a/src/a.js b/src/a.js\n--- a/src/a.js\n+++ b/src/a.js\n@@ -1 +1 @@\n-old\n+new\n"


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    for path in ("src/a.js", "packages/one/src/a.js", "packages/two/src/a.js"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_bytes(b"old\n")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    git(tmp_path, "add", "--all")
    git(tmp_path, "commit", "-q", "--no-verify", "-m", "start")
    return tmp_path


def test_a_patch_lands_in_the_folder_of_the_project(repository: Path) -> None:
    apply_patch(repository, PATCH, "packages/one")
    assert git(repository, "diff", "--name-only").split() == ["packages/one/src/a.js"]
    apply_patch(repository, PATCH)
    assert git(repository, "diff", "--name-only").split() == ["packages/one/src/a.js", "src/a.js"]


def test_recent_files_are_named_from_the_folder(repository: Path) -> None:
    assert recent_files(repository / "packages/one") == ["src/a.js"]
    assert len(recent_files(repository)) == 3


@pytest.mark.parametrize("folder", ["packages/none", "..", "packages/../..", "/", "src/a.js"])
def test_a_folder_outside_the_repository_is_refused(repository: Path, folder: str) -> None:
    with pytest.raises(Stopped, match="no folder"):
        _project_folder(argparse.Namespace(tree=repository, folder=folder))


def test_the_whole_repository_and_a_real_folder_are_accepted(repository: Path) -> None:
    assert _project_folder(argparse.Namespace(tree=repository, folder="")) == repository.resolve()
    assert _project_folder(argparse.Namespace(tree=repository, folder="packages/one")).name == "one"
