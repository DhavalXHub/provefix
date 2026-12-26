# Decisions

Newest last. Each line says what was decided and why.

## 27 December 2026

- **Commit address.** Git has a personal address set globally. These two repositories use the GitHub noreply address, so the personal one is not published.
- **Folder name.** Windows refused to rename the project folder while the app had it open. The command is in [BLOCKED.md](BLOCKED.md).
- **No hosted model.** `.env.local` does not exist and Wrangler is not logged in, so neither Workers AI, OpenRouter nor NVIDIA can be used. The plan for this case was to test with hand-written answers only. An open model on the GitHub runner is better: it costs nothing, needs no account and gives real runs.
- **GitHub's terms.** Hosted runners may be used for "the production, testing, deployment, or publication of the software project associated with the repository", and not to place a burden out of proportion to the benefit. Provefix runs on the repository that it is installed in, and the benchmark tests Provefix itself. At most 4 jobs run at once, and models are downloaded only by runs that need them.
- **Skills that were read.** superpowers `522986d`, claude-skills `2a77592` (architecture-designer), last30days `d95277f`, ui-ux-pro-max `6ee57c6`, unslop `86c7e48`, ponytail `c018488`, humanizer `772ddef`. Their files were read and followed by hand, not installed.
- **Last 30 Days was not run.** The skill contains code that reads browser cookies. A normal web search and Hacker News' public search did the same job.
- **Brainstorming.** The skill asks for approval of a design. The master prompt already answers its questions, so it counts as the approval.
- **ripgrep is not used.** tree-sitter already reads every source file, so a second search tool would add nothing.
- **actionlint does not know `$/` actions yet.** One message about that form is ignored in `.github/actionlint.yaml`. zizmor checks the same lines.
- **Models write patches, not search and replace.** Asked for exact search-and-replace edits, the writer still put `-` and `+` in front of its lines. The answer is now a patch, and fixed code turns each hunk into an exact search and replace. Line numbers are ignored, because models get them wrong.
- **The repository's own linter tidies the new test.** Two good tests were refused for an unused import. `ruff --fix` now runs on the new test in the sandbox, before the test is judged.
- **A package that had been renamed.** The Workers test tool printed that it now has another name. Its message was checked against npm's record, Cloudflare's documentation and Cloudflare's repository before the new package was installed.
- **How the benchmark's bugs were chosen.** `bench/collect.py` searches merged fixes from May 2026 or later, which is after both models were made. The rules are a permissive licence, a linked bug report, an added test, at most 3 files and 40 changed lines, and one bug for each repository. A hash decides the order, so nobody picks bugs that look easy.
- **Issue texts are not copied.** The benchmark stores the address and a checksum of each issue and reads the text when it runs.

### Speed of open models on a free runner

One question with about 2,400 tokens of code, answered with one edit. Measured on 26 December 2026 (UTC) with llama.cpp b13723. All of them made a correct edit, except Qwen2.5-Coder-7B, whose tool call was not valid.

| Model | Runner | Reads, tokens/s | Writes, tokens/s | Seconds |
|---|---|---|---|---|
| gpt-oss-20b | x64 | 14.8 | 5.4 | 241 |
| gpt-oss-20b | Arm | 16.8 | 10.8 | 177 |
| Qwen3-Coder-30B, 2-bit | x64 | 22.8 | 6.6 | 130 |
| Qwen3-Coder-30B, 2-bit | Arm | 9.1 | 5.9 | 302 |
| GLM-4.7-Flash, 2-bit | x64 | 14.3 | 4.4 | 247 |
| Qwen3.5-9B, 4-bit | Arm | 24.6 | 7.1 | 128 |
| Qwen2.5-Coder-7B, 4-bit | Arm | 19.1 | 6.4 | 159 |

Starting pair: gpt-oss-20b writes and Qwen3.5-9B checks, on Arm. A trial on the tuning bugs decides the final pair.
