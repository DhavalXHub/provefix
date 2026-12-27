"""The pull request and the comment that people read. All text from outside is shown as plain text."""

import re

from provefix.types import SEARCH, Proof, RunRecord, StopReason

COMMENT_WORDS = 120
HEADLINES = {
    StopReason.UNCLEAR_REPORT: "I could not tell what the bug is",
    StopReason.NOT_A_BUG: "This does not look like a bug",
    StopReason.UNSUPPORTED_PROJECT: "I cannot work on this kind of project yet",
    StopReason.SETUP_FAILED: "I could not install the project or run its tests",
    StopReason.COULD_NOT_REPRODUCE: "I could not reproduce this",
    StopReason.NO_VALID_FIX: "I found no fix that I can prove",
    StopReason.BROKE_OTHER_TESTS: "Every fix that I tried broke other tests",
    StopReason.PROTECTED_FILES: "The fix would change a protected file",
    StopReason.BUDGET_USED: "I reached a limit before I had proof",
    StopReason.UNSAFE_REQUEST: "This issue asks for something that I must not do",
    StopReason.RUN_FAILED: "Something in Provefix itself broke",
}


def cut(text: str, limit: int = 300) -> str:
    """Cut a long text, and show that it was cut."""
    return text if len(text) <= limit else f"{text[: limit - 1].rstrip()}…"


def quiet(text: str, limit: int = 300) -> str:
    """Make text one line that notifies nobody: no mentions, no links and no references to other issues."""
    text = cut(re.sub(r"\s+", " ", text).strip(), limit)
    text = re.sub(r"(https?://|www\.)\S+", "[link removed]", text, flags=re.IGNORECASE)
    text = re.sub(r"@(?=\w)", "@\u200b", text)
    return re.sub(r"(#|\bGH-)(?=\d)", "\\1\u200b", text)


def plain(text: str, limit: int = 300) -> str:
    """Quiet text for Markdown. HTML and formatting show as the characters that they are."""
    return re.sub(r"([\\`*_{}\[\]<>|~#!&])", r"\\\1", quiet(text, limit))


def fenced(text: str, limit: int = 600) -> str:
    """Show program output in a code block that the text cannot close."""
    text = text[:limit].rstrip()
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{text}\n{fence}"


def title(record: RunRecord) -> str:
    return f"Fix #{record.issue.number}: {quiet(record.issue.title, 80)}"


def pull_request(record: RunRecord, second: Proof, page: str, folder: str = "") -> str:
    """Describe a proven fix. Every number comes from a real test run."""
    proof = record.proof
    if proof is None or not proof.complete or not second.complete:
        raise ValueError("there is no complete proof")
    error = next(case for case in proof.before[0].cases if case.outcome == "failed")
    test_path = f"{folder}/{record.test_path}" if folder else record.test_path
    outside = [f"Tests outside of the folder {folder}."] if folder else []
    unchecked = "\n".join(f"- {plain(line)}" for line in [*record.unchecked, *outside])
    checks = (
        f"\nThe repository's own checks ({plain(', '.join(second.checks))}) report nothing new.\n"
        if second.checks
        else ""
    )
    search = next((step.summary for step in reversed(record.steps) if step.name == SEARCH), "Not done")
    models = ", ".join(f"{plain(name)} ({plain(role)})" for role, name in record.models.items())
    return f"""Fixes #{record.issue.number}

**What was wrong.** {plain(record.problem, 500)}

**What changed.** {plain(record.change, 500)}

| Check | Result |
|---|---|
| New test on the original code | Failed {len(proof.before)} of {len(proof.before)} with {plain(error.error_type or "an error")} |
| Same test with the fix | Passed {len(proof.after)} of {len(proof.after)} |
| Tests that passed before | {proof.still_passing} of {proof.passed_before} still pass |
| All of this again on a second machine | Yes. There, {second.still_passing} of {second.passed_before} still pass |
| Search for cases that the fix gets wrong | {plain(search)} |
{checks}
The new test failed like this before the fix:

{fenced(error.message)}

**Check it yourself.** Run `{test_path}` on this branch, then undo the change to the other files and run it again. It must fail.

**Not checked**
{unchecked}

Models: {models}. {record.usage.requests} requests, {record.usage.input_tokens + record.usage.output_tokens} tokens, {record.seconds / 60:.0f} minutes.
[Every step of this run]({page})

This is a draft. A person has to review it before it is merged."""


def not_opened(branch: str, page: str) -> str:
    """Say that there is a proven fix, and what keeps GitHub from opening the pull request."""
    return f"""**I have a proven fix, but GitHub did not let me open the pull request.**

Usually one setting of this repository is off: Actions, General, "Allow GitHub Actions to create and approve pull requests". Switch it on, then choose "Re-run failed jobs" in the workflow run. Its log has the exact error. If the branch `{branch}` exists, the fix is there.

[Every step of this run]({page})"""


def stopped(record: RunRecord, page: str) -> str:
    """Say in at most 120 words why there is no pull request."""
    if record.stop_reason is None:
        raise ValueError("the run did not stop")
    parts = [f"**{HEADLINES[record.stop_reason]}, so I opened no pull request.**", plain(record.stop_detail, 320)]
    if record.help_wanted:
        parts.append(f"What would help: {plain(record.help_wanted, 200)}")
    ending = f"Reason: `{record.stop_reason}`. [Every step of this run]({page})"
    words = " \n\n".join(parts).split(" ")
    text = " ".join(words[: COMMENT_WORDS - len(ending.split())])
    return f"{text}\n\n{ending}"
