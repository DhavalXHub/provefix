"""Runs repository code as a separate user in bubblewrap, with no network and hard limits.

Linux only. There is no fallback that runs code without the sandbox.
"""

import subprocess
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import Protocol

from provefix.proxy import PORT, registry_proxy
from provefix.types import CommandResult

ROOT = Path("/srv/provefix")
TOOLS = Path("/opt/provefix")
OUTPUT_LIMIT = 20_000_000
"""Stops endless output. Large test suites with many failures print several million characters."""
KEEP_OUTPUT = 12_000


@dataclass(frozen=True)
class Limits:
    seconds: int = 300
    memory_mb: int = 2048
    processes: int = 256
    cpus: int = 2


class Runner(Protocol):
    """What the rest of Provefix needs from a sandbox."""

    def install(self, tree: Path, script: str, limits: Limits) -> CommandResult: ...

    def run(
        self, files: Mapping[str, str], script: str, limits: Limits, report: str = ""
    ) -> tuple[CommandResult, str]: ...


@dataclass
class Sandbox:
    """The real sandbox. ``install`` prepares one copy of the repository. Every ``run`` gets a fresh copy of that."""

    _count: int = field(default=0, init=False)

    def prepare(self) -> None:
        script = files("provefix").joinpath("setup-sandbox.sh").read_text(encoding="utf-8")
        subprocess.run(["sudo", "bash", "-s", "--", str(PORT)], input=script, text=True, check=True)  # noqa: S603, S607

    def install(self, tree: Path, script: str, limits: Limits) -> CommandResult:
        """Copy the repository in and install its dependencies. Only package registries can be reached."""
        archive = subprocess.Popen(  # noqa: S603
            ["tar", "-C", str(tree), "--exclude=./.git", "-cf", "-", "."],  # noqa: S607
            stdout=subprocess.PIPE,
        )
        subprocess.run(  # noqa: S603
            [*_as_user(), "tar", "-C", str(ROOT / "base"), "--no-same-owner", "-xf", "-"],
            stdin=archive.stdout,
            check=True,
        )
        if archive.wait() != 0:
            raise RuntimeError("the repository could not be copied into the sandbox")
        # Large packages are unpacked on the disk, because /tmp is in memory.
        script = f"mkdir -p /env/tmp; ({script}\n); code=$?; rm -rf /env/tmp; exit $code"
        with registry_proxy():
            return self._execute(script, ROOT / "base", limits, install=True)

    def run(self, files: Mapping[str, str], script: str, limits: Limits, report: str = "") -> tuple[CommandResult, str]:
        """Run a script in a fresh copy with ``files`` written over it. Return the result and the report file."""
        self._count += 1
        work = ROOT / "runs" / str(self._count)
        self._user("cp", "-a", str(ROOT / "base"), str(work))
        try:
            for path, text in files.items():
                self._execute('mkdir -p "$(dirname "$1")" && cat > "$1"', work, Limits(seconds=20), (path,), text)
            result = self._execute(script, work, limits)
            content = self._execute('cat -- "$1"', work, Limits(seconds=20), (report,), whole=True) if report else None
        finally:
            self._user("rm", "-rf", "--one-file-system", str(work))
        return result, content.output if content and content.exit_code == 0 else ""

    def _user(self, *argv: str) -> None:
        subprocess.run([*_as_user(), *argv], check=True)  # noqa: S603

    def _execute(
        self,
        script: str,
        work: Path,
        limits: Limits,
        args: Sequence[str] = (),
        stdin: str = "",
        install: bool = False,
        whole: bool = False,
    ) -> CommandResult:
        """Run a script in the sandbox. Without ``whole``, only the start and the end of long output are kept."""
        argv = [*_with_limits(limits), *_bubblewrap(work, install), "/bin/sh", "-c", script, "sh", *args]
        started = time.monotonic()
        code, output, stopped_by = _capture(argv, stdin, limits.seconds + 15, OUTPUT_LIMIT)
        if not stopped_by and code != 0 and time.monotonic() - started >= limits.seconds:
            stopped_by = "time"
        return CommandResult(
            command=script,
            exit_code=code,
            seconds=round(time.monotonic() - started, 2),
            output=output if whole else shorten(output),
            stopped_by=stopped_by,  # type: ignore[arg-type]
        )


def shorten(output: str, keep: int = KEEP_OUTPUT) -> str:
    """Keep the start and the end of long output, where the useful lines are."""
    if len(output) <= keep:
        return output
    half = keep // 2
    return f"{output[:half]}\n[{len(output) - keep} characters left out]\n{output[-half:]}"


def _as_user() -> list[str]:
    return ["sudo", "-u", "pfsandbox", "env", "-i", "PATH=/usr/bin:/bin", "--chdir=/"]


def _with_limits(limits: Limits) -> list[str]:
    properties = {
        "MemoryMax": f"{limits.memory_mb}M",
        "MemorySwapMax": "0",
        "TasksMax": str(limits.processes),
        "RuntimeMaxSec": str(limits.seconds),
        "CPUQuota": f"{limits.cpus * 100}%",
        "NoNewPrivileges": "yes",
        "KillMode": "control-group",
        "OOMPolicy": "kill",
        "LimitCORE": "0",
        "LimitNOFILE": "4096",
    }
    options = [item for name, value in properties.items() for item in ("-p", f"{name}={value}")]
    return ["sudo", "systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--uid=pfsandbox", *options]


def _bubblewrap(work: Path, install: bool) -> list[str]:
    environment = {
        "PATH": f"/env/bin:{TOOLS}/bin:/usr/local/bin:/usr/bin:/bin",
        "HOME": "/tmp",  # noqa: S108
        "LANG": "C.UTF-8",
        "TZ": "UTC",
        "CI": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",
    }
    if install:
        proxy = f"http://127.0.0.1:{PORT}"
        environment |= {"HTTPS_PROXY": proxy, "HTTP_PROXY": proxy, "UV_PYTHON_DOWNLOADS": "never", "UV_NO_CACHE": "1"}
        environment |= {"TMPDIR": "/env/tmp", "npm_config_cache": "/env/tmp/npm"}
        # The copy has no history, and these tools read the version from it.
        environment |= {"SETUPTOOLS_SCM_PRETEND_VERSION": "0.0.1", "PBR_VERSION": "0.0.1"}
        environment |= {"POETRY_DYNAMIC_VERSIONING_BYPASS": "0.0.1", "UV_DYNAMIC_VERSIONING_BYPASS": "0.0.1"}
    variables = [item for name, value in environment.items() for item in ("--setenv", name, value)]
    env_mount = "--bind" if install else "--ro-bind"
    return [
        "/usr/bin/bwrap", "--unshare-all", *(["--share-net"] if install else []), "--die-with-parent", "--new-session",
        "--cap-drop", "ALL", "--clearenv", *variables,
        "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
        "--ro-bind-try", "/lib64", "/lib64", "--ro-bind-try", "/etc/ssl", "/etc/ssl",
        "--ro-bind-try", "/etc/alternatives", "/etc/alternatives", "--ro-bind", str(ROOT / "hosts"), "/etc/hosts",
        "--ro-bind", str(TOOLS), str(TOOLS),
        "--proc", "/proc", "--dev", "/dev", "--size", str(512 * 1024 * 1024), "--tmpfs", "/tmp",  # noqa: S108
        env_mount, str(ROOT / "env"), "/env", "--bind", str(work), "/work", "--chdir", "/work",
    ]  # fmt: skip


def _capture(argv: list[str], stdin: str, seconds: int, limit: int) -> tuple[int, str, str]:
    """Run a command and stop it when it takes too long or prints too much."""
    process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)  # noqa: S603
    if process.stdin is None or process.stdout is None:
        raise RuntimeError("the sandbox command has no pipes")
    stopped: list[str] = []

    def stop(reason: str) -> None:
        stopped.append(reason)
        process.terminate()

    timer = threading.Timer(seconds, stop, ("time",))
    timer.start()
    chunks = bytearray()
    try:
        threading.Thread(target=_feed, args=(process, stdin), daemon=True).start()
        while data := process.stdout.read1(65536):  # type: ignore[attr-defined]
            chunks += data
            if len(chunks) > limit:
                stop("output")
                break
        process.stdout.close()
        code = process.wait(timeout=30)
    except subprocess.TimeoutExpired:
        process.kill()
        code = process.wait()
    finally:
        timer.cancel()
    return code, bytes(chunks[:limit]).decode("utf-8", "replace"), stopped[0] if stopped else ""


def _feed(process: subprocess.Popen[bytes], text: str) -> None:
    if process.stdin is None:
        return
    try:
        process.stdin.write(text.encode())
        process.stdin.close()
    except OSError:
        return
