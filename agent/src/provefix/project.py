"""Finds out how a repository is installed and tested."""

import json
import re
import tomllib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from provefix.rules import is_test_file
from provefix.types import Stopped, StopReason

REPORT = ".provefix-report.xml"
PYTHON_VERSIONS = ("3.12", "3.13", "3.11", "3.10", "3.9")
TEST_GROUPS = ("test", "tests", "testing", "dev")


@dataclass(frozen=True)
class Project:
    language: str
    install: str
    test: str
    """The test command. ``{files}`` is replaced by the test files, or by nothing for the whole suite."""
    new_test: str
    """The path for a new test file. ``{number}`` is the issue number."""
    checks: tuple[tuple[str, str], ...] = ()
    """The repository's own linters and type checkers, each with its name and command."""
    tidy: str = ""
    """The repository's own command that sorts imports and removes unused ones in ``{file}``."""

    def test_script(self, files: tuple[str, ...] = ()) -> str:
        return self.test.replace("{files}", " ".join(f"'{file}'" for file in files))


def detect(root: Path, files: dict[str, str]) -> Project:
    names = {path.name for path in root.iterdir()}
    if names & {"pyproject.toml", "setup.py", "setup.cfg"} or (
        any(path.endswith(".py") for path in files) and "package.json" not in names
    ):
        return _python(root, files)
    if "package.json" in names:
        return _javascript(root, files)
    raise Stopped(
        StopReason.UNSUPPORTED_PROJECT, "This is not a Python, JavaScript or TypeScript project that I can recognise."
    )


def _python(root: Path, files: dict[str, str]) -> Project:
    config = _toml(root / "pyproject.toml")
    project = config.get("project", {})
    version = _python_version(str(project.get("requires-python", "")))
    installable = bool(project or "build-system" in config or (root / "setup.py").exists())
    extras = [name for name in TEST_GROUPS if name in project.get("optional-dependencies", {})]
    groups = [name for name in TEST_GROUPS if name in config.get("dependency-groups", {})]
    requirements = [
        path.relative_to(root).as_posix()
        for path in sorted([*root.glob("*requirements*.txt"), *root.glob("requirements/*.txt")])
        if re.search(r"test|dev", path.name) and not path.is_symlink()
    ]
    target = f"-e '.[{','.join(extras)}]'" if extras else "-e ."
    full = " ".join([
        "pytest",
        *([target] if installable else []),
        *(f"--group {name}" for name in groups),
        *(f"-r '{path}'" for path in requirements),
    ])  # fmt: skip
    simple = "pytest -e ." if installable else "pytest"
    pip = "uv pip install --quiet --python /env/bin/python"
    install = (
        "export UV_PYTHON_INSTALL_DIR=/opt/provefix/python\n"
        f"uv venv --quiet --allow-existing --python {version} /env &&\n"
        f"{{ {pip} {full} || {{ echo 'Trying again with the package and pytest only'; {pip} {simple}; }}; }}"
    )
    pytest = f"python -m pytest -q -p no:cacheprovider -o junit_family=xunit1 --junitxml={REPORT}"
    test = f"{pytest} {{files}}; code=$?; [ $code -ne 4 ] || {{ {pytest} -o addopts= {{files}}; code=$?; }}; exit $code"
    new_test = f"{_test_folder(files, '.py')}/test_issue_{{number}}.py"
    checks = _python_checks(root, config)
    tidy = "ruff check --quiet --fix --exit-zero '{file}'" if "ruff" in dict(checks) else ""
    return Project("python", install, test, new_test, checks, tidy)


def _python_checks(root: Path, config: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    tools = config.get("tool", {})
    checks = {
        "ruff": ("ruff" in tools or _has(root, "ruff.toml", ".ruff.toml"), "ruff check --output-format=concise ."),
        "flake8": (_has(root, ".flake8"), "flake8 ."),
        "mypy": ("files" in tools.get("mypy", {}) or "packages" in tools.get("mypy", {}), "mypy"),
    }
    return tuple((name, f"command -v {name} || exit 127; {run}") for name, (used, run) in checks.items() if used)


def _has(root: Path, *names: str) -> bool:
    return any((root / name).exists() for name in names)


def _python_version(requires: str) -> str:
    """Pick a version that the project allows. Only simple limits such as ``>=3.9,<3.12`` are read."""
    lower = [int(m) for m in re.findall(r">=?\s*3\.(\d+)", requires)]
    upper = [int(m) for m in re.findall(r"<\s*3\.(\d+)", requires)]
    for version in PYTHON_VERSIONS:
        minor = int(version.split(".")[1])
        if all(minor >= low for low in lower) and all(minor < high for high in upper):
            return version
    raise Stopped(StopReason.UNSUPPORTED_PROJECT, f"The project needs Python {requires}, which I cannot provide.")


def _javascript(root: Path, files: dict[str, str]) -> Project:
    package = _json(root / "package.json")
    used = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
    script = str(package.get("scripts", {}).get("test", ""))
    typescript = any(is_test_file(path) and path.endswith((".ts", ".tsx")) for path in files)
    if "vitest" in used:
        test = f"npx --no-install vitest run --reporter=default --reporter=junit --outputFile.junit={REPORT} {{files}}"
    elif "jest" in used:
        test = f"npx --no-install jest --ci --json --outputFile={REPORT} {{files}}"
    elif "node --test" in script or "node:test" in " ".join(text for path, text in files.items() if is_test_file(path)):
        test = f"node --test --test-reporter=spec --test-reporter-destination=stdout --test-reporter=junit --test-reporter-destination={REPORT} {{files}}"
    else:
        raise Stopped(
            StopReason.UNSUPPORTED_PROJECT,
            "I can run tests with Vitest, Jest and Node's own test runner, and found none of them.",
        )
    if (root / "pnpm-lock.yaml").exists() or (root / "yarn.lock").exists():
        raise Stopped(
            StopReason.UNSUPPORTED_PROJECT, "The project uses pnpm or Yarn. I can only install with npm so far."
        )
    locked = (root / "package-lock.json").exists()
    install = (
        "npm ci --no-audit --no-fund --ignore-scripts"
        if locked
        else "npm install --no-audit --no-fund --ignore-scripts"
    )
    checks = {
        "tsc": ("typescript" in used and _has(root, "tsconfig.json"), "tsc --noEmit --pretty false"),
        "eslint": ("eslint" in used, "eslint --format unix ."),
    }
    return Project(
        "typescript" if typescript else "javascript",
        install,
        test,
        _new_js_test(files, typescript),
        tuple((name, f"npx --no-install {run}") for name, (known, run) in checks.items() if known),
    )


def _new_js_test(files: dict[str, str], typescript: bool) -> str:
    tests = [path for path in files if is_test_file(path)]
    endings = Counter("".join(PurePosixPath(path).suffixes[-2:]) for path in tests)
    ending = endings.most_common(1)[0][0] if endings else (".test.ts" if typescript else ".test.js")
    folder = Counter(str(PurePosixPath(path).parent) for path in tests).most_common(1)
    return f"{folder[0][0] if folder else 'test'}/issue-{{number}}{ending}"


def _test_folder(files: dict[str, str], ending: str) -> str:
    folders = Counter(str(PurePosixPath(path).parent) for path in files if is_test_file(path) and path.endswith(ending))
    if not folders:
        return "tests"
    most = max(folders.values())
    return min((folder for folder, count in folders.items() if count == most), key=len)


def _toml(path: Path) -> dict[str, Any]:
    if not path.exists() or path.is_symlink():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise Stopped(StopReason.SETUP_FAILED, f"{path.name} cannot be read: {error}") from error


def _json(path: Path) -> dict[str, Any]:
    try:
        content = json.loads(path.read_text(encoding="utf-8")) if not path.is_symlink() else {}
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise Stopped(StopReason.SETUP_FAILED, f"{path.name} cannot be read: {error}") from error
    return content if isinstance(content, dict) else {}
