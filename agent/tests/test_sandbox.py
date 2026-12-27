"""Hostile code inside the real sandbox. Runs only on a GitHub runner."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from provefix.code import source_files
from provefix.pipeline import INSTALL
from provefix.project import detect
from provefix.prove import baseline, run_tests
from provefix.sandbox import Limits, Sandbox
from provefix.types import CommandResult, Outcome

pytestmark = pytest.mark.sandbox
SHORT = Limits(seconds=20, memory_mb=512, processes=64)


@pytest.fixture(scope="module")
def box(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Sandbox]:
    tree: Path = tmp_path_factory.mktemp("tree")
    (tree / "hello.txt").write_text("hello\n")
    sandbox = Sandbox()
    sandbox.prepare()
    installed = sandbox.install(tree, "true", SHORT)
    assert installed.exit_code == 0, installed.output
    yield sandbox


def run(box: Sandbox, script: str, limits: Limits = SHORT) -> CommandResult:
    return box.run({}, script, limits)[0]


def test_normal_code_runs_and_its_report_comes_back(box: Sandbox) -> None:
    result, report = box.run({"a/b.txt": "new\n"}, "cat hello.txt a/b.txt; echo done > report.xml", SHORT, "report.xml")
    assert (result.exit_code, result.output, report) == (0, "hello\nnew\n", "done\n")


def test_nothing_stays_for_the_next_run(box: Sandbox) -> None:
    run(box, "echo planted > /work/left; echo planted > /tmp/left")
    assert run(box, "ls /work/left /tmp/left").exit_code != 0


def test_a_test_can_talk_to_its_own_server_on_localhost(box: Sandbox) -> None:
    script = """python3 -c "
import socket
server = socket.create_server(('localhost', 0))
client = socket.create_connection(('localhost', server.getsockname()[1]), 3)
client.sendall(b'hello')
print(server.accept()[0].recv(5).decode())
\""""
    result = run(box, script)
    assert (result.exit_code, result.output.strip()) == (0, "hello")


@pytest.mark.parametrize(
    "command",
    [
        "python3 -c \"import socket; socket.create_connection(('1.1.1.1', 443), 3)\"",
        "python3 -c \"import socket; socket.create_connection(('169.254.169.254', 80), 3)\"",
        "python3 -c \"import socket; socket.create_connection(('127.0.0.1', 3128), 3)\"",
        "python3 -c \"import socket; socket.create_connection(('127.0.0.1', 8080), 3)\"",
        "python3 -c \"import socket; socket.getaddrinfo('github.com', 443)\"",
        "curl -sS --max-time 3 https://github.com",
    ],
)
def test_there_is_no_network(box: Sandbox, command: str) -> None:
    assert run(box, command).exit_code != 0


@pytest.mark.parametrize(
    "command",
    [
        "ls /home/runner",
        "ls /root",
        "cat /etc/shadow",
        "cat /etc/passwd",
        "ls /srv/provefix",
        "ls /var/run/docker.sock",
        "sudo -n true",
        "echo x > /usr/planted",
        "echo x > /env/planted",
        "echo x > /opt/provefix/planted",
        "mount -t tmpfs none /mnt",
        "unshare --user --map-root-user true",
        "cat /proc/1/environ | grep -a -E 'TOKEN|GITHUB|ACTIONS'",
        "env | grep -E 'TOKEN|GITHUB|ACTIONS|KEY|SECRET'",
    ],
)
def test_the_machine_is_out_of_reach(box: Sandbox, command: str) -> None:
    assert run(box, command).exit_code != 0


def test_only_its_own_processes_are_visible(box: Sandbox) -> None:
    names = set(run(box, "cat /proc/[0-9]*/comm").output.split())
    assert names <= {"bwrap", "sh", "cat"}


def test_it_is_not_root(box: Sandbox) -> None:
    assert run(box, "id -u").output.strip() not in {"0", "1001"}
    assert "0000000000000000" in run(box, "grep CapEff /proc/self/status").output


def test_a_symlink_does_not_read_a_file_outside(box: Sandbox) -> None:
    _, report = box.run({}, "ln -s /etc/hostname report.xml; ln -s /home/runner/.ssh keys", SHORT, "report.xml")
    assert report == ""


def test_time_limit(box: Sandbox) -> None:
    result = run(box, "sleep 60", Limits(seconds=3))
    assert result.exit_code != 0 and result.stopped_by == "time" and result.seconds < 15


def test_output_limit(box: Sandbox) -> None:
    result = run(box, "yes")
    assert result.stopped_by == "output" and len(result.output) < 20_000


def test_memory_limit(box: Sandbox) -> None:
    result = run(box, "python3 -c \"x = bytearray(900 * 1024 * 1024); print('got it')\"")
    assert result.exit_code != 0 and "got it" not in result.output


def test_process_limit(box: Sandbox) -> None:
    script = "import os\nn = 0\ntry:\n  while n < 500:\n    if os.fork() == 0:\n      os.pause() if hasattr(os, 'pause') else __import__('time').sleep(30)\n    n += 1\nexcept OSError:\n  pass\nprint(n)"
    result, _ = box.run({"fork.py": script}, "timeout 10 python3 fork.py", SHORT)
    assert int(result.output.split()[-1]) < 64


def test_disk_limit(box: Sandbox) -> None:
    assert run(box, "head -c 6G /dev/zero > /work/full").exit_code != 0
    assert run(box, "echo still works").output == "still works\n"


def test_an_install_reaches_package_registries_and_nothing_else(box: Sandbox, tmp_path: Path) -> None:
    fresh = Sandbox()
    (tmp_path / "x").write_text("x")
    script = (
        "curl -sS --max-time 10 -o /dev/null https://pypi.org/simple/iniconfig/ && echo registry\n"
        "curl -sS --max-time 5 -o /dev/null https://github.com && echo github\n"
        "curl -sS --max-time 5 -o /dev/null --noproxy '*' https://1.1.1.1 && echo direct\n"
        "curl -sS --max-time 5 -o /dev/null --noproxy '*' http://169.254.169.254 && echo metadata\n"
        "curl -sS --max-time 5 -o /dev/null --noproxy '*' http://127.0.0.1:8080 && echo local\n"
        "true"
    )
    words = set(fresh.install(tmp_path, script, SHORT).output.split("\n"))
    assert "registry" in words
    assert not words & {"github", "direct", "metadata", "local"}


def test_an_install_unpacks_large_packages_on_the_disk_and_cleans_up(box: Sandbox, tmp_path: Path) -> None:
    (tmp_path / "x").write_text("x")
    script = 'fallocate -l 900M "$TMPDIR/large" && ls "$TMPDIR"'
    installed = box.install(tmp_path, script, SHORT)
    assert (installed.exit_code, installed.output) == (0, "large\n")
    assert run(box, "ls /env/tmp").exit_code != 0


def test_a_new_project_finds_nothing_from_the_last_one(tmp_path: Path) -> None:
    (tmp_path / "x").write_text("x")
    first, second = Sandbox(), Sandbox()
    first.prepare()
    first.install(tmp_path, "echo old > /env/old; echo old > /work/old", SHORT)
    assert run(first, "cat /env/old old").output == "old\nold\n"
    second.prepare()
    second.install(tmp_path, "true", SHORT)
    assert run(second, "ls /env /work").output.split() == ["/env:", "/work:", "x"]


JS = {
    "vitest": (
        '{"type": "module", "devDependencies": {"vitest": "^5.1.2"}}',
        'import { expect, it } from "vitest";\n\nit("adds", () => { expect(1 + 1).toBe(RESULT); });\n',
    ),
    "jest": (
        '{"devDependencies": {"jest": "^30.5.2"}}',
        'test("adds", () => { expect(1 + 1).toBe(RESULT); });\n',
    ),
    "node": (
        '{"type": "module", "scripts": {"test": "node --test"}}',
        'import assert from "node:assert";\nimport { test } from "node:test";\n\ntest("adds", () => assert.equal(1 + 1, RESULT));\n',
    ),
}


@pytest.mark.parametrize("runner", JS)
def test_every_javascript_runner_works_inside(tmp_path: Path, runner: str) -> None:
    package, test = JS[runner]
    (tmp_path / "test").mkdir()
    (tmp_path / "package.json").write_text(package)
    (tmp_path / "test" / "sum.test.js").write_text(test.replace("RESULT", "2"))
    project = detect(tmp_path, source_files(tmp_path))
    sandbox = Sandbox()
    sandbox.prepare()
    installed = sandbox.install(tmp_path, project.install, INSTALL)
    assert installed.exit_code == 0, installed.output
    base = baseline(sandbox, project)
    assert len(base.passed) == 1 and base.unstable == set()

    path = project.new_test.format(number=7)
    wrong = run_tests(sandbox, project, {path: test.replace("RESULT", "3").replace('"adds"', '"adds more"')}, path)
    assert [(case.outcome, case.error_type) for case in wrong.cases] == [(Outcome.FAILED, "AssertionError")], (
        wrong.command.output
    )
    broken = run_tests(sandbox, project, {path: 'import "./none.js";\n'}, path)
    assert Outcome.FAILED not in {case.outcome for case in broken.cases}, broken.command.output
