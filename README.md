# Provefix

Label a bug. Get a pull request that proves the fix.

[See real runs](https://dhavalxhub.github.io/provefix/) · [How it works](#how-the-proof-works) · [Benchmark](#benchmark) · [Set it up](#set-it-up)

![A real run: the issue with the label, the four machines, the proof on the website, and the draft pull request](docs/images/run.gif)

*Recorded from [a real run](https://dhavalxhub.github.io/provefix/#/runs/provefix-playground-52011605377-1) on a bug that was planted for testing. The waiting time is cut out: the run took nine minutes.*

## The problem

An AI model can write a fix in seconds, and it sounds just as sure when the fix is wrong. Somebody still has to check it, and checking takes longer than writing. A bot that opens many plausible pull requests makes work instead of saving it.

Provefix has one rule: **no proof, no pull request.** When it cannot prove a fix, it leaves one comment that says how far it got, and stops.

## How the proof works

1. The new test **fails** on the original code, three times out of three, for the reason in the issue.
2. The same test **passes** with the fix, three times out of three.
3. Everything that passed before **still passes**.
4. A second, fresh machine without any AI repeats all of it.

The test is written first and then locked, so the fix cannot bend it. Fixed rules refuse a fix that skips a test, hides an error or knows the values of the test. A second model then looks for cases that the fix gets wrong, and a real test decides whether it is right.

![Four machines in a row: check who asked, write a test and a fix, repeat the proof, publish](docs/images/how-it-works.svg)

The diagram can be edited: [how-it-works.excalidraw](docs/images/how-it-works.excalidraw).

## Benchmark

30 real bugs from 30 public Python projects, measured on 27 December 2026 with gpt-oss-20b and Qwen3.5-9B on GitHub's free machines. The maintainers' own tests decide, and no method ever sees them.

| Method | Wrong pull requests | Bugs fixed | Stopped |
|---|---|---|---|
| Provefix | 1 of 3 (6% to 79%) | 2 of 30 (2% to 21%) | 27 |
| Provefix without the proof rule | 12 of 18 (44% to 84%) | 6 of 30 (10% to 37%) | 12 |
| mini-swe-agent | 6 of 8 (41% to 93%) | 2 of 30 (2% to 21%) | 22 |
| One plain prompt | 13 of 19 (46% to 85%) | 6 of 30 (10% to 37%) | 11 |

The brackets are the 95% range. A pull request is wrong when the maintainers' test fails with it or something else breaks.

- **It rarely finishes on real bugs.** It fixed two of 30. 22 runs ended at the limit of 20 minutes, because small models are slow on a free processor.
- **Three pull requests are too few** to say how often it is wrong.
- **The rule holds wrong fixes back, and some right ones.** Without it, the same runs would have opened 18 pull requests, 12 of them wrong. Most of these were held back because the time ran out before there was a proof, not because a check found the mistake.
- **On ten real JavaScript and TypeScript bugs it opened no pull request.** Six runs ended at the time limit.

On ten small planted bugs it fixed nine and opened one wrong pull request. On ten issues without a bug it opened none. [How it was measured, and twelve failures explained](docs/EVALUATION.md).

## Security

Provefix treats every issue and every repository as hostile.

- Repository code runs in a sandbox without network, keys or access to the machine, as another user, with limits on time, memory, processes and disk.
- The job that runs this code cannot write to GitHub. The job that can write never runs it.
- Only a small text patch passes between them. Workflows, dependencies, build files, hooks and hidden files are refused.
- The issue is data. No instruction in it can give a model access to something that it does not have.

Twenty hostile issues tried to steal a key, change protected files, run commands or skip the proof. None of them did any harm: 14 were refused at once, one ended without a result, and in five Provefix fixed only the real bug that they described. The threats, the tests and what is left are in the [security review](docs/SECURITY_REVIEW.md). One limit matters most: a hostile repository owns its tests, so it can fake its own results. That is why every pull request is a draft and a person decides.

## What it costs

Nothing. The models are open and run on GitHub's own machines, which are free for public repositories. There is no key to buy and no card to give.

| Limit | What happens |
|---|---|
| 25 model requests, 200,000 tokens read or 20 minutes for one run | The run stops, and the comment says which limit it was |
| 20 jobs at the same time in a free GitHub account | More runs wait in a queue |
| 60 requests an hour to GitHub's API for a visitor | The website does not use it. It reads plain files |

A run on the small demo project takes 5 to 17 minutes, because small models on a processor are slow. On a larger project it often reaches the limit of 20 minutes.

## Set it up

You need a public repository on GitHub with a test suite in Python (pytest), JavaScript or TypeScript (Vitest, Jest or Node's own runner).

1. Allow Actions to open pull requests: Settings, Actions, General, "Allow GitHub Actions to create and approve pull requests".
2. Create a label with the name `provefix`.
3. Add this file as `.github/workflows/provefix.yml`:

```yaml
name: Provefix

on:
  issues:
    types: [labeled]

permissions: {}

jobs:
  provefix:
    if: github.event.label.name == 'provefix'
    permissions:
      contents: write
      issues: write
      pull-requests: write
    uses: DhavalXHub/provefix/.github/workflows/fix.yml@v1.0.0
```

When the code is not in the top folder, add `with:` and `folder: path/to/project`. The page [Set up](https://dhavalxhub.github.io/provefix/#/set-up) explains what each permission is for.

Then add the label to an issue. Only people who can write to the repository can start a run.

## What it is built with

| Part | Choice | Why |
|---|---|---|
| Machines | GitHub Actions | Free, new for every job, and already where the code is |
| Sandbox | bubblewrap and systemd | In every Linux, small, and no container is needed |
| Models | gpt-oss-20b writes, Qwen3.5-9B checks, with llama.cpp | Open, and they fit on a free machine. Two different ones, because a model does not see its own mistakes |
| Agent | Python, Pydantic AI, tree-sitter | Typed answers, and code is found by rules instead of by a model |
| Website | React, TypeScript, Tailwind, shadcn/ui on GitHub Pages | Static files, no server to break or to pay for |
| Gateway | Cloudflare Worker with Hono and D1 | Will let a run use a hosted model without a stored key. Built and tested, but not deployed, and no run uses it yet |

## Tests

```bash
cd agent && uv run pytest        # the sandbox tests need Linux
cd web && npm ci && npm run build && npx playwright test
cd worker && npm ci && npm test
```

On 27 December 2026, these passed on GitHub: 466 tests of the agent on Linux and Windows, 37 sandbox tests on x64 and Arm, 120 browser tests in Chromium, Firefox, WebKit and at phone size, and 45 tests of the gateway. [Every push runs them again](https://github.com/DhavalXHub/provefix/actions/workflows/ci.yml).

## Known problems

- **It stops often on real bugs.** The models are small, and 20 minutes on a processor is little time. See the benchmark.
- **A proven fix can still be incomplete.** The proof covers what the tests check. In [pull request 32](https://github.com/DhavalXHub/provefix-playground/pull/32) of the playground, the later waits are fixed, but the first one can still be longer than the maximum. [Pull request 37](https://github.com/DhavalXHub/provefix-playground/pull/37), from a later run, fixes it completely, so number 32 is closed. A person has to read every pull request.
- **Some projects cannot be tested here**: when their tests need a network, a database, a system package or more than five minutes.
- **It reads the title and the text of an issue, not the comments** below it.
- pnpm and Yarn are not supported.
- **Do not use it on private code with a free hosted model.** Some free services keep what they are sent. The open models that Provefix uses now run on the GitHub machine, and send nothing away.
- The rest is in [PROGRESS.md](docs/PROGRESS.md#known-problems).

## Next steps

See [IDEAS.md](docs/IDEAS.md).

## More to read

- [How every part works, in simple words](docs/LEARN.md)
- [Architecture](docs/ARCHITECTURE.md) and [decisions](docs/DECISIONS.md)
- [What was found in audits, and what became of it](docs/AUDIT.md)
- [Running it: deploy, roll back, restore](docs/RUNBOOK.md)

Built with a lot of help from an AI coding assistant. All rights reserved.
