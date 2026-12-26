"""Finds candidate bugs for the benchmark: merged fixes with a linked bug report and a test.

Usage: python bench/collect.py python 2026-06-01 > .work/candidates.json
It only reads GitHub's public API, through the ``gh`` command. ``bench/check.py`` decides which candidates are usable.
"""

import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any

LICENCES = {"MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "ISC", "0BSD", "Unlicense"}
TEST = re.compile(r"(^|/)(tests?|testing|__tests__|spec)/|(^|/)test_[^/]*\.py$|_test\.py$|\.(test|spec)\.[cm]?[jt]sx?$")
HARMLESS = re.compile(
    r"\.(md|rst|txt)$|(^|/)(changes|changelog|news|docs?|\.changeset)(/|\.|$)|(^|/)AUTHORS", re.IGNORECASE
)
CODE = {"python": (".py",), "javascript": (".js", ".mjs", ".cjs", ".ts", ".mts", ".cts")}
QUERY = """
query($search: String!, $after: String) {
  search(query: $search, type: ISSUE, first: 30, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes { ... on PullRequest {
      number mergedAt changedFiles additions
      mergeCommit { oid parents(first: 1) { nodes { oid } } }
      files(first: 20) { nodes { path additions deletions } }
      closingIssuesReferences(first: 3) { nodes { number title body createdAt repository { nameWithOwner } labels(first: 10) { nodes { name } } } }
      repository { nameWithOwner stargazerCount diskUsage isArchived licenseInfo { spdxId } }
    } }
  }
}"""


def search(text: str, after: str | None) -> dict[str, Any]:
    fields = ["-f", f"query={QUERY}", "-f", f"search={text}", *(["-f", f"after={after}"] if after else [])]
    done = subprocess.run(
        ["gh", "api", "graphql", *fields], capture_output=True, text=True, encoding="utf-8", timeout=90
    )
    if done.returncode:
        print(done.stderr[:200], file=sys.stderr)
        return {"nodes": [], "pageInfo": {"hasNextPage": False}}
    result: dict[str, Any] = json.loads(done.stdout)["data"]["search"]
    return result


def candidate(pull: dict[str, Any], language: str) -> dict[str, Any] | None:
    repository, commit = pull["repository"], pull["mergeCommit"]
    issues = [
        issue
        for issue in pull["closingIssuesReferences"]["nodes"]
        if issue["repository"]["nameWithOwner"] == repository["nameWithOwner"]
    ]
    if not commit or len(issues) != 1 or pull["changedFiles"] > 12:
        return None
    if (
        (repository["licenseInfo"] or {}).get("spdxId") not in LICENCES
        or repository["isArchived"]
        or repository["diskUsage"] > 80_000
    ):
        return None
    paths = [file["path"] for file in pull["files"]["nodes"]]
    tests = [path for path in paths if TEST.search(path)]
    code = [path for path in paths if path not in tests and not HARMLESS.search(path)]
    test_files = [path for path in tests if path.endswith(CODE[language])]
    changed = sum(file["additions"] + file["deletions"] for file in pull["files"]["nodes"] if file["path"] in code)
    if (
        not test_files
        or not 1 <= len(code) <= 3
        or changed > 60
        or not all(path.endswith(CODE[language]) for path in code)
    ):
        return None
    issue = issues[0]
    if not 120 <= len(issue["body"]) <= 6000 or issue["createdAt"] > pull["mergedAt"]:
        return None
    return {
        "repository": repository["nameWithOwner"],
        "issue": issue["number"],
        "fix": pull["number"],
        "base": commit["parents"]["nodes"][0]["oid"],
        "merge": commit["oid"],
        "fixed_at": pull["mergedAt"][:10],
        "licence": repository["licenseInfo"]["spdxId"],
        "stars": repository["stargazerCount"],
        "code": code,
        "tests": tests,
        "changed_lines": changed,
        "title": issue["title"],
        "body": issue["body"],
    }


def one_period(period: tuple[str, str, date, date]) -> list[dict[str, Any]]:
    language, name, start, end = period
    found, after = [], None
    for _ in range(3):
        text = f"is:pr is:merged linked:issue language:{name} label:bug merged:{start}..{end} archived:false"
        page = search(text, after)
        bugs = [candidate(pull, language) for pull in page["nodes"] if pull]
        found += [bug for bug in bugs if bug and bug["stars"] >= 30]
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]
    print(name, start, len(found), file=sys.stderr, flush=True)
    return found


def main() -> None:
    language, start = sys.argv[1], date.fromisoformat(sys.argv[2])
    names = ["python"] if language == "python" else ["typescript", "javascript"]
    days = [start + timedelta(days=offset) for offset in range(0, (date.today() - start).days, 4)]
    periods = [(language, name, day, day + timedelta(days=3)) for day in days for name in names]
    with ThreadPoolExecutor(max_workers=5) as pool:
        bugs = {f"{bug['repository']}/{bug['fix']}": bug for found in pool.map(one_period, periods) for bug in found}
    json.dump(sorted(bugs.values(), key=lambda bug: bug["fixed_at"]), sys.stdout, indent=1)


main()
