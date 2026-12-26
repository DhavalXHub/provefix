"""The few GitHub API calls that Provefix needs."""

from dataclasses import dataclass, field
from typing import Any

import httpx

USER_AGENT = "provefix"


@dataclass
class GitHub:
    repository: str
    token: str
    _http: httpx.Client = field(init=False)

    def __post_init__(self) -> None:
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        }
        headers["X-GitHub-Api-Version"] = "2022-11-28"
        self._http = httpx.Client(
            base_url=f"https://api.github.com/repos/{self.repository}", headers=headers, timeout=30
        )

    def may_write(self, login: str) -> bool:
        """Return whether a person can push to the repository."""
        answer = self._http.get(f"/collaborators/{login}/permission")
        if answer.status_code == httpx.codes.NOT_FOUND:
            return False
        permission: str = self._read(answer)["permission"]
        return permission in {"admin", "write"}

    def comment(self, issue: int, body: str) -> str:
        url: str = self._read(self._http.post(f"/issues/{issue}/comments", json={"body": body}))["html_url"]
        return url

    def draft_pull_request(self, title: str, body: str, branch: str, base: str) -> str:
        content = {"title": title, "body": body, "head": branch, "base": base, "draft": True}
        url: str = self._read(self._http.post("/pulls", json=content))["html_url"]
        return url

    def _read(self, answer: httpx.Response) -> Any:
        if answer.is_error:
            raise RuntimeError(
                f"GitHub refused {answer.request.method} {answer.request.url.path}: {answer.status_code} {answer.text[:300]}"
            )
        return answer.json()
