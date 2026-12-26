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

### Speed of open models on a free runner

One question with about 2,400 tokens of code, answered with one edit. Measured on 26 December 2026 (UTC) with llama.cpp b13723. All of them made a correct edit.

| Model | Runner | Reads, tokens/s | Writes, tokens/s | Seconds |
|---|---|---|---|---|
| gpt-oss-20b | x64 | 14.8 | 5.4 | 241 |
| gpt-oss-20b | Arm | 16.8 | 10.8 | 177 |
| Qwen3-Coder-30B, 2-bit | x64 | 22.8 | 6.6 | 130 |
| Qwen3-Coder-30B, 2-bit | Arm | 9.1 | 5.9 | 302 |
| GLM-4.7-Flash, 2-bit | x64 | 14.3 | 4.4 | 247 |
| Qwen3.5-9B, 4-bit | Arm | 24.6 | 7.1 | 128 |

Starting pair: gpt-oss-20b writes and Qwen3.5-9B checks, on Arm. A trial on the tuning bugs decides the final pair.
