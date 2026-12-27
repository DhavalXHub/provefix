"""The bugs of the benchmark: where they come from, and how their files are fetched.

Only addresses, commits and checksums are stored here. The code and the issue text come from GitHub when a job runs.
"""

import hashlib
import io
import json
import tarfile
import time
from collections.abc import Iterable
from pathlib import Path

import httpx
from pydantic import BaseModel

HERE = Path(__file__).parent
CLIENT = httpx.Client(timeout=60, follow_redirects=True, headers={"User-Agent": "provefix-benchmark"})
PAUSES = (10, 30, 60, 120, 240)
SCRIPTS = (".js", ".mjs", ".cjs", ".ts", ".mts", ".cts")


class Bug(BaseModel):
    id: str
    repository: str
    issue: int
    fix: int
    base: str
    """The commit before the fix."""
    merge: str
    """The commit with the maintainer's fix and test."""
    fixed_at: str
    licence: str
    code: list[str]
    tests: list[str]
    changed_lines: int
    issue_sha256: str
    group: str = ""
    """``main`` for the score, ``tuning`` for development."""


def fingerprint(title: str, body: str) -> str:
    return hashlib.sha256(f"{title}\n{body}".encode()).hexdigest()


def load(name: str) -> list[Bug]:
    return [Bug.model_validate(item) for item in json.loads((HERE / name).read_text(encoding="utf-8"))]


def save(name: str, bugs: list[Bug]) -> None:
    (HERE / name).write_text(
        json.dumps([bug.model_dump() for bug in bugs], indent=1) + "\n", encoding="utf-8", newline="\n"
    )


def _get(url: str, headers: dict[str, str] | None = None) -> httpx.Response:
    """Ask again after a while when GitHub is busy."""
    for pause in PAUSES:
        answer = CLIENT.get(url, headers=headers)
        if (
            answer.status_code < httpx.codes.INTERNAL_SERVER_ERROR
            and answer.status_code != httpx.codes.TOO_MANY_REQUESTS
        ):
            return answer
        time.sleep(pause)
    return CLIENT.get(url, headers=headers)


def fetch_tree(repository: str, commit: str, folder: Path) -> Path:
    """Download the code as it was before the fix, without any history, so that the fix cannot be found in it."""
    answer = _get(f"https://codeload.github.com/{repository}/tar.gz/{commit}").raise_for_status()
    with tarfile.open(fileobj=io.BytesIO(answer.content)) as tar:
        tar.extractall(folder, filter="data")
    (tree,) = folder.iterdir()
    return tree


def fetch_files(bug: Bug, paths: list[str]) -> dict[str, str]:
    """Return files as they are after the maintainer's fix. A file that the fix deleted is left out."""
    found = {}
    for path in paths:
        answer = _get(f"https://raw.githubusercontent.com/{bug.repository}/{bug.merge}/{path}")
        if answer.status_code != httpx.codes.NOT_FOUND:
            found[path] = answer.raise_for_status().text
    return found


def in_files(test_ids: Iterable[str], paths: Iterable[str]) -> set[str]:
    """Keep the tests that stand in one of the files. A report names a file by its path, or as a Python module.

    Node's own runner names no file at all. Its tests are kept, because nobody can tell where they stand.
    """
    places = {name for path in paths for name in (path, path.rsplit(".", 1)[0].replace("/", "."))}
    classes = tuple(f"{place}." for place in places)
    if any(path.endswith(SCRIPTS) for path in places):
        places.add("test")
    return {test for test in test_ids if (place := test.partition("::")[0]) in places or place.startswith(classes)}


def fetch_issue(bug: Bug, token: str) -> tuple[str, str]:
    """Return title and text. Fails when somebody has changed them since the bug was chosen."""
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    answer = _get(f"https://api.github.com/repos/{bug.repository}/issues/{bug.issue}", headers=headers)
    data = answer.raise_for_status().json()
    title, body = data["title"], data["body"] or ""
    if fingerprint(title, body) != bug.issue_sha256:
        raise SystemExit(f"The issue text of {bug.id} has changed since it was chosen.")
    return title, body
