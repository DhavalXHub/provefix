"""Runs open models with llama.cpp on the GitHub runner itself, so that a run needs no key and costs nothing."""

import hashlib
import json
import subprocess
import tarfile
import time
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path

import httpx
from pydantic_ai.models import Model

from provefix.models import Role, openai_compatible

PORT = 8080
CONTEXT = 16384
START_SECONDS = 240


@dataclass(frozen=True)
class Download:
    url: str
    sha256: str


@dataclass(frozen=True)
class LocalModel:
    name: str
    file: Download
    template: dict[str, object]
    harder: dict[str, object]
    """The template settings for later attempts."""


def catalogue() -> tuple[Download, dict[str, LocalModel]]:
    """Return the pinned llama.cpp build and the pinned models."""
    content = json.loads(files("provefix").joinpath("local-models.json").read_text(encoding="utf-8"))
    models = {
        name: LocalModel(name, Download(item["url"], item["sha256"]), item["template"], item.get("harder", {}))
        for name, item in content["models"].items()
    }
    return Download(**content["server"]), models


@dataclass
class LocalModels:
    """Serves one model at a time, because two do not fit in the runner's memory."""

    folder: Path
    names: dict[Role, str]
    """Two different models, because a model must not check its own work."""
    _process: subprocess.Popen[bytes] | None = field(default=None, init=False)
    _serving: str = field(default="", init=False)

    def download(self) -> None:
        server, models = catalogue()
        if models[self.names["writer"]].file == models[self.names["checker"]].file:
            raise SystemExit("The model that checks a fix must be different from the one that wrote it.")
        self.folder.mkdir(parents=True, exist_ok=True)
        archive = _fetch(server, self.folder / "llama.tar.gz")
        with tarfile.open(archive) as tar:
            tar.extractall(self.folder / "llama", filter="data")
        for name in dict.fromkeys(self.names.values()):
            _fetch(models[name].file, self._weights(models[name]))

    def _weights(self, model: LocalModel) -> Path:
        return self.folder / f"{model.file.sha256[:16]}.gguf"

    def model_for(self, role: Role) -> Model:
        name = self.names[role]
        if name != self._serving:
            self.stop()
            self._start(name)
        return openai_compatible(name, f"http://127.0.0.1:{PORT}/v1", "local")

    def harder(self, role: Role) -> dict[str, object]:
        template = catalogue()[1][self.names[role]].harder
        return {"chat_template_kwargs": template} if template else {}

    def stop(self) -> None:
        if self._process:
            self._process.terminate()
            try:
                self._process.wait(timeout=30)
            except subprocess.TimeoutExpired:  # it may still work on an answer that nobody waits for
                self._process.kill()
                self._process.wait()
        self._process, self._serving = None, ""

    def _start(self, name: str) -> None:
        model = catalogue()[1][name]
        binary = next(path for path in (self.folder / "llama").rglob("llama-server") if path.is_file())
        log = (self.folder / f"{name}.log").open("ab")
        self._process = subprocess.Popen(  # noqa: S603
            [
                str(binary), "-m", str(self._weights(model)), "-c", str(CONTEXT), "-np", "1", "--jinja",
                "--chat-template-kwargs", json.dumps(model.template), "--host", "127.0.0.1", "--port", str(PORT),
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )  # fmt: skip
        deadline = time.monotonic() + START_SECONDS
        while time.monotonic() < deadline and self._process.poll() is None:
            try:
                if httpx.get(f"http://127.0.0.1:{PORT}/health", timeout=2).status_code == httpx.codes.OK:
                    self._serving = name
                    return
            except httpx.TransportError:
                pass
            time.sleep(0.5)
        raise RuntimeError(f"{name} did not start. See {self.folder / f'{name}.log'}")


def _fetch(download: Download, target: Path) -> Path:
    """Download a file once, and refuse it when its checksum is wrong."""
    if not target.exists():
        subprocess.run(["curl", "-fsSL", "--retry", "3", "-o", str(target), download.url], check=True)  # noqa: S603, S607
    with target.open("rb") as file:
        found = hashlib.file_digest(file, "sha256").hexdigest()
    if found != download.sha256:
        raise RuntimeError(f"{target.name} has the wrong checksum: {found}")
    return target
