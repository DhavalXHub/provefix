"""Finds out how a repository is installed and tested."""

import json
import re
import tomllib
from collections import Counter
from configparser import ConfigParser
from configparser import Error as ConfigParserError
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from packaging.specifiers import InvalidSpecifier, SpecifierSet

from provefix.rules import has_test_name, is_test_file
from provefix.types import Stopped, StopReason

REPORT = ".provefix-report.xml"
ESLINT = ".provefix-eslint.json"
CHECKED = ".provefix-checks.txt"
SHOW_ESLINT = (
    f"[ -s {ESLINT} ] && node -e '"
    f'for (const file of JSON.parse(require("fs").readFileSync("{ESLINT}")))'
    " for (const found of file.messages)"
    ' console.log(file.filePath + ":" + found.line + ":" + found.column + ": " + found.message)'
    "'"
)
"""ESLint 9 can no longer print one line for each finding."""
JS_TEST_ENDING = re.compile(r"[.\-_](?:test|spec)\.[cm]?[jt]sx?$")
PYTHON_VERSIONS = ("3.12", "3.13", "3.11", "3.10", "3.9")
NODE_TEST = "node:test"
NEWEST_PATCH = 99
"""Higher than any real one."""
TEST_GROUPS = ("test", "tests", "testing", "dev")


@dataclass(frozen=True)
class Project:
    language: str
    install: str
    test: str
    """The test command. ``{files}`` is replaced by one test file, or by nothing for the whole suite."""
    new_test: str
    """The path for a new test file. ``{number}`` is the issue number."""
    checks: tuple[tuple[str, str], ...] = ()
    """The repository's own linters and type checkers, each with its name and command."""
    tidy: str = ""
    """The repository's own command that sorts imports and removes unused ones in ``{file}``."""
    before_file: str = ""
    """What the test command needs in front of a single file."""
    own_test: str = ""
    """What a test file for this test runner contains. Other parts of the project can use another runner."""

    def test_script(self, files: tuple[str, ...] = ()) -> str:
        return self.test.replace("{files}", " ".join(f"{self.before_file}'{file}'" for file in files))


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
    extras = [name for name in TEST_GROUPS if name in project.get("optional-dependencies", _old_extras(root))]
    groups = [name for name in TEST_GROUPS if name in config.get("dependency-groups", {})]
    wanted = re.compile("test|dev" if installable else "test|dev|^requirements")
    requirements = [
        path.relative_to(root).as_posix()
        for path in sorted([*root.glob("*requirements*.txt"), *root.glob("requirements/*.txt")])
        if wanted.search(path.name) and not path.is_symlink()
    ]
    parts = [
        *(f"-e '.[{name}]'" for name in extras),
        *(f"--group {name}" for name in groups),
        *(f"-r '{path}'" for path in requirements),
    ]
    test = (
        "python -m pytest -q --color=no -p no:cacheprovider --continue-on-collection-errors"
        f" -o junit_family=xunit1 --junitxml={REPORT}"
    )
    test = f"{test} {{files}}; code=$?; [ $code -ne 4 ] || {{ {test} -o addopts= {{files}}; code=$?; }}; exit $code"
    install = _python_install(version, "-e ." if installable else "", parts)
    new_test = f"{_test_folder(files, '.py')}/test_issue_{{number}}.py"
    checks = _python_checks(root, config)
    tidy = "ruff check --quiet --fix --exit-zero '{file}'" if "ruff" in dict(checks) else ""
    return Project("python", install, test, new_test, checks, tidy)


def _python_install(version: str, package: str, parts: list[str]) -> str:
    """Install everything at once. If that fails, install the package first and then every part that works."""
    pip = "uv pip install --quiet --python /env/bin/python"
    everything = " ".join(["pytest", *([package] if package else []), *parts])
    # Some packages cannot be built from a copy, and only their dependencies are needed to run the tests.
    alone = f"{{ {pip} pytest -e . || {pip} pytest -r pyproject.toml; }}" if package else f"{pip} pytest"
    single = "".join(f"{pip} {part} || echo 'Went on without this part'; " for part in parts)
    return (
        "export UV_PYTHON_INSTALL_DIR=/opt/provefix/python\n"
        f"uv venv --quiet --allow-existing --python {version} /env &&\n"
        f"{{ {pip} {everything} || {{ echo 'Trying again, one part after the other'; {alone} && {{ {single}true; }}; }}; }}"
    )


def _old_extras(root: Path) -> set[str]:
    """Return the names of the extras in ``setup.cfg``."""
    config = ConfigParser(interpolation=None)
    try:
        config.read(root / "setup.cfg", encoding="utf-8")
    except (ConfigParserError, UnicodeDecodeError):
        return set()
    return set(config["options.extras_require"]) if "options.extras_require" in config else set()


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
    """Pick a version that the project allows. The newest patch of it has to fit, because the runner has that one."""
    try:
        allowed = SpecifierSet(requires)
    except InvalidSpecifier:
        allowed = SpecifierSet()
    for patch in (NEWEST_PATCH, 0):
        for version in PYTHON_VERSIONS:
            if allowed.contains(f"{version}.{patch}"):
                return version
    raise Stopped(StopReason.UNSUPPORTED_PROJECT, f"The project needs Python {requires}, which I cannot provide.")


def _javascript(root: Path, files: dict[str, str]) -> Project:
    package = _json(root / "package.json")
    used = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
    script = str(package.get("scripts", {}).get("test", ""))
    tests = {path: text for path, text in files.items() if is_test_file(path)}
    own_test = ""
    if "vitest" in used:
        test = f"NO_COLOR=1 npx --no-install vitest run --reporter=default --reporter=junit --outputFile.junit={REPORT} {{files}}"
    elif "jest" in used:
        test = f"NO_COLOR=1 npx --no-install jest --ci --json --outputFile={REPORT} {{files}}"
    elif "node --test" in script or any(NODE_TEST in text for text in tests.values()):
        own_test = NODE_TEST
        tests = {path: text for path, text in tests.items() if NODE_TEST in text} or tests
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
    typescript = any(path.endswith((".ts", ".tsx")) for path in tests)
    checks = {
        "tsc": ("typescript" in used and _has(root, "tsconfig.json"), "tsc --noEmit --pretty false"),
        "eslint": (
            "eslint" in used,
            f"eslint --format json --output-file {ESLINT} .; code=$?; {SHOW_ESLINT}; exit $code",
        ),
    }
    return Project(
        "typescript" if typescript else "javascript",
        install,
        test,
        _new_js_test(tests, typescript),
        tuple((name, f"npx --no-install {run}") for name, (known, run) in checks.items() if known),
        before_file="--runTestsByPath " if "jest" in used and "vitest" not in used else "",
        own_test=own_test,
    )


def _new_js_test(files: dict[str, str], typescript: bool) -> str:
    tests = [path for path in files if has_test_name(path)] or list(files)
    endings = Counter(found.group() for path in tests if (found := JS_TEST_ENDING.search(path)))
    ending = endings.most_common(1)[0][0] if endings else (".test.ts" if typescript else ".test.js")
    folder = Counter(str(PurePosixPath(path).parent) for path in tests).most_common(1)
    return f"{folder[0][0] if folder else 'test'}/issue-{{number}}{ending}"


def _test_folder(files: dict[str, str], ending: str) -> str:
    tests = [path for path in files if is_test_file(path) and path.endswith(ending)]
    tests = [path for path in tests if has_test_name(path)] or tests
    folders = Counter(str(PurePosixPath(path).parent) for path in tests)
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
