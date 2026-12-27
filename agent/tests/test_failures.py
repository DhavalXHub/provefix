"""What happens when something outside Provefix breaks. Every run must still end with an honest sentence."""

import subprocess
import sys
import threading
from collections.abc import Iterator, Mapping
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from helpers import AGREES, BUG, SILENT, OwnCodeRunner, Script, a_fix, a_run, a_test, an_issue

from provefix import words
from provefix.local_models import LocalModels
from provefix.models import Brain, Budget, openai_compatible
from provefix.questions import ISSUE_LIMIT, issue_text
from provefix.sandbox import Limits
from provefix.types import CommandResult, RunRecord, StopReason


@pytest.fixture
def provider() -> Iterator[tuple[HTTPServer, dict[str, tuple[int, str]]]]:
    """A real server on this machine that gives the answer that a test chose."""
    chosen: dict[str, tuple[int, str]] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            status, text = chosen["answer"]
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Retry-After", "0")
            self.end_headers()
            self.wfile.write(text.encode())

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server, chosen
    server.shutdown()
    server.server_close()


def ended(tmp_path: Path, port: int) -> RunRecord:
    run = a_run(tmp_path, Script([]))
    run.brain = Brain(lambda role: openai_compatible(role, f"http://127.0.0.1:{port}/v1", "test-key"), Budget())
    record = run.execute()
    assert record.status == "stopped" and not record.patch
    assert "test-key" not in record.model_dump_json()
    assert record.stop_detail in words.stopped(record, "https://example.org/run")
    return record


@pytest.mark.parametrize(
    ("status", "text", "reason", "sentence"),
    [
        (429, '{"error": {"message": "slow down"}}', StopReason.BUDGET_USED, "The limit of the AI provider is used up"),
        (401, '{"error": {"message": "wrong key"}}', StopReason.RUN_FAILED, "refused the key"),
        (503, "<html>Service unavailable</html>", StopReason.RUN_FAILED, "answered with error 503"),
        (200, "<html>Welcome to the hotel network</html>", StopReason.RUN_FAILED, "gave no readable answer"),
        (200, "{}", StopReason.RUN_FAILED, "gave no readable answer"),
    ],
)
def test_a_provider_with_a_problem(
    tmp_path: Path,
    provider: tuple[HTTPServer, dict[str, tuple[int, str]]],
    status: int,
    text: str,
    reason: StopReason,
    sentence: str,
) -> None:
    server, chosen = provider
    chosen["answer"] = (status, text)
    record = ended(tmp_path, server.server_port)
    assert record.stop_reason == reason and sentence in record.stop_detail


def test_a_provider_or_gateway_that_is_down(tmp_path: Path) -> None:
    closed = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    closed.server_close()
    record = ended(tmp_path, closed.server_port)
    assert (
        record.stop_reason == StopReason.RUN_FAILED and record.stop_detail == "The AI provider gave no readable answer."
    )


class HangingRunner(OwnCodeRunner):
    """Stands in for tests that never end. The real time limit is tested in ``test_sandbox.py``."""

    def __init__(self, folder: Path, hangs_with: str) -> None:
        super().__init__(folder)
        self.hangs_with = hangs_with

    def run(self, files: Mapping[str, str], script: str, limits: Limits, report: str = "") -> tuple[CommandResult, str]:
        if any(self.hangs_with in text for text in files.values()) or not self.hangs_with:
            return CommandResult(command=script, exit_code=1, seconds=limits.seconds, output="", stopped_by="time"), ""
        return super().run(files, script, limits, report)


def test_existing_tests_that_hang(tmp_path: Path) -> None:
    run = a_run(tmp_path, Script([BUG]))
    run.runner = HangingRunner(tmp_path, "")
    record = run.execute()
    assert record.stop_reason == StopReason.SETUP_FAILED and "longer than 5 minutes" in record.stop_detail


def test_a_fix_that_hangs_is_no_fix(tmp_path: Path) -> None:
    hanging = a_fix({"path": "shop.py", "patch": "-    share = total // parts\n+    while True:\n+        share = 0"})
    run = a_run(tmp_path, Script([BUG, a_test(), AGREES, SILENT, hanging, hanging, hanging]))
    run.runner = HangingRunner(tmp_path, "while True")
    record = run.execute()
    assert record.status == "stopped" and record.stop_reason in {StopReason.NO_VALID_FIX, StopReason.BROKE_OTHER_TESTS}
    assert not record.patch


def test_a_huge_issue_is_shortened_for_the_model(tmp_path: Path) -> None:
    issue = an_issue(
        body="`split_evenly(10, 3)` returns [3, 3, 3], not [4, 3, 3].\n" + "log line\n" * 7000 + "Version 2.1"
    )
    assert len(issue.body) > 60_000
    text = issue_text(issue)
    assert len(text) < ISSUE_LIMIT + 200 and "[4, 3, 3]" in text and "Version 2.1" in text
    script = Script([BUG, a_test(), AGREES, SILENT, a_fix(), {"reason": "It is right.", "concerns": []}])
    record = a_run(tmp_path, script, issue).execute()
    assert record.status == "proven" and all(len(question) < 20_000 for _, question in script.asked)


@pytest.mark.parametrize("files", [{"README.md": "# Nothing here yet"}, {"empty.py": ""}])
def test_an_empty_repository(tmp_path: Path, files: dict[str, str]) -> None:
    record = a_run(tmp_path, Script([BUG]), files=files).execute()
    assert record.status == "stopped" and record.stop_reason in {
        StopReason.UNSUPPORTED_PROJECT,
        StopReason.SETUP_FAILED,
    }
    assert record.stop_detail


def test_an_issue_without_text(tmp_path: Path) -> None:
    unclear = {"kind": "unclear", "expected": "", "actual": "", "missing": "Which function is wrong?"}
    record = a_run(tmp_path, Script([unclear]), an_issue(title="help", body="")).execute()
    assert record.stop_reason == StopReason.UNCLEAR_REPORT and record.help_wanted == "Which function is wrong?"


def test_a_model_server_that_does_not_stop_is_ended(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Busy(subprocess.Popen[bytes]):
        def terminate(self) -> None:
            """Go on with the work, as a server does that is in the middle of an answer."""

        def wait(self, timeout: float | None = None) -> int:
            return super().wait(None if timeout is None else 0.1)

    models = LocalModels(tmp_path, {"writer": "gpt-oss-20b", "checker": "qwen3.5-9b"})
    server = Busy([sys.executable, "-c", "import time; time.sleep(60)"])
    monkeypatch.setattr(models, "_process", server)
    models.stop()
    assert server.returncode
