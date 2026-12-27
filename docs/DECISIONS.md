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
- **How the benchmark's bugs were chosen.** `bench/collect.py` searched for fixes that were merged from April 2026 on. The models were published before that: gpt-oss-20b in August 2025 and Qwen3.5-9B on 27 February 2026. The oldest fix in the list is from 3 April 2026. The rules are a permissive licence, a linked bug report, an added test, at most 3 files and 40 changed lines, and one bug for each repository. A hash decides the order, so nobody picks bugs that look easy.
- **Issue texts are not copied.** The benchmark stores the address and a checksum of each issue and reads the text when it runs.

- **Code answers are plain text, not JSON.** Inside JSON, the writer filled code fields with short filler text. As a plain answer with fenced blocks, the same model writes the whole test. Small answers, such as yes or no with a reason, stay JSON.
- **"This is not a bug" needs a quoted sentence.** Two yes-or-no questions made both models call a real bug documented behaviour. Now each model picks one of three answers and must quote the sentence from the code that says so. Fixed code checks that the sentence exists, and both models must agree.
- **Refused attempts.** The reason comes after the refused answer, because the model otherwise copied its own answer again. The same patch twice is refused without running it. Later attempts use a higher temperature and more thinking.
- **Installing real projects.** The first check of real projects failed for reasons that had nothing to do with a bug. Unpacking now happens on the disk instead of in memory, a version that is read from the git history gets a fixed value, one part that fails does not stop the others, and one test file that cannot load does not stop the rest.
- **`folder` setting.** A repository can hold several projects. The setting names the one that the issue is about. It was needed as soon as the playground had JavaScript packages next to Python.
- **JavaScript test runners.** Vitest, Jest and Node's own runner are supported. Vitest and Node report a file that cannot load as a failed test, which would have counted as "the bug is reproduced". `reports.py` tells the two apart.
- **impeccable runs only in CI.** The npm package downloads a program and starts it. The download is checked against a checksum, but it still runs somebody else's binary, so it runs on GitHub and not on the laptop. Version 4.13.21 was read first.
- **Slow projects are left out of the benchmark.** A candidate is ruled out when its tests take four minutes or more, because Provefix runs them at least five times.

- **Fixed rules, measured on real fixes.** A rule that refuses special cases also refuses right fixes, so it was tried on 125 fixes by maintainers, from candidates outside of the main set. The first version refused 34 of them, the present one 7. Four of them hide an error or look at `sys.modules`, one changes a protected folder, and two use a value of the test in a table or as an answer. The issue filter was tried on 337 real reports from the same candidates: 9 refused before, 3 now.
- **One bug of the main set was replaced before the run.** For `rosys` 516, the only test that changed its result had nothing to do with the bug. It most likely changes its mind. The replacement is the next usable candidate in the order of the hash. That order would have moved a tuning bug into the main set, so the five tuning bugs are now fixed by name. The replacement was one of the 125 fixes that the rules were measured on. The present rules accept its fix, and nothing was changed because of it. Provefix had never been run on it.
- **The second model sees the whole function.** In the first trial, a proven fix for a planted bug kept the promise of the issue and broke one in the docstring. The second model had asked the right question, but nobody could answer it without the docstring. A case that a test has confirmed now binds every later fix.
- **Empty lines do not count when a patch is placed.** Models often write one empty line where the file has two. Three right fixes were refused for that in one run.
- **The linter sorts the imports of a fix**, in a file that it had no complaints about before. The repository's own rule stays, and an attempt is not lost over the order of two lines.
- **The second opinion about a promise gets one sentence.** Both models must agree before a run stops with "this is not a bug". The writer had to find the sentence again by itself, filled the field with anything, and then chose at random. Now it gets the sentence that the checker found, and says what follows from it.
- **A forgotten space.** In a patch, a line without a change starts with a space. Qwen forgot it often, and two right fixes were refused for that. Now it no longer matters.
- **Room for the reason.** The second model gives a reason before its answer. In the trials, 24 of 37 reasons were cut at 300 characters, and at least once the answer after a cut reason was the opposite of it. Now the limit is twice as long, and the question asks for one or two short sentences.
- **Endless answers.** When a later attempt thinks without an end, it is asked again with less thinking. When a first attempt gives no usable answer, it is asked again with more.

### Speed of open models on a free runner

One question with about 2,400 tokens of code, answered with one edit. Measured on 26 December 2026 (UTC) with llama.cpp b13723, by the workflow `probe.yml`. All of them made a correct edit, except Qwen2.5-Coder-7B, whose tool call was not valid.

| Model | Runner | Reads, tokens/s | Writes, tokens/s | Seconds |
|---|---|---|---|---|
| gpt-oss-20b | x64 | 14.8 | 5.4 | 241 |
| gpt-oss-20b | Arm | 16.8 | 10.8 | 177 |
| Qwen3-Coder-30B, 2-bit | x64 | 22.8 | 6.6 | 130 |
| Qwen3-Coder-30B, 2-bit | Arm | 9.1 | 5.9 | 302 |
| GLM-4.7-Flash, 2-bit | x64 | 14.3 | 4.4 | 247 |
| Qwen3.5-9B, 4-bit | Arm | 24.6 | 7.1 | 128 |
| Qwen2.5-Coder-7B, 4-bit | Arm | 19.1 | 6.4 | 159 |

### Which model writes, and which one checks

Both ways round were tried on the tuning set: 10 planted bugs and 5 real ones, on 27 December 2026 (UTC). The runs are [52022517628](https://github.com/DhavalXHub/provefix/actions/runs/52022517628) and [52035629833](https://github.com/DhavalXHub/provefix/actions/runs/52035629833).

| | gpt-oss-20b writes, Qwen3.5-9B checks | Qwen3.5-9B writes, gpt-oss-20b checks |
|---|---|---|
| Planted bugs fixed | 10 of 10 | 6 of 10 |
| Real bugs fixed | 1 of 5 | 0 of 5 |
| Wrong pull requests | 0 of 11 | 0 of 6 |
| Answers that could not be used | 3 of 121 | 1 of 98 |
| Median tokens of a run, read and written | 6,731 and 2,345 | 5,549 and 1,475 |

**Choice: gpt-oss-20b writes, and Qwen3.5-9B checks.** The second trial ran on a slightly newer version, so this is not a perfect comparison, but the difference is large. One real bug of the second trial ended with "could not reproduce" and could not be scored, because the tests of its repository print more than the 2 MB that were allowed. The limit is 20 MB now.
