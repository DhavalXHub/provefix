# Progress

Last update: 27 December 2026. Read this file first after a restart, then `git log`.

## Phases

| Phase | State | Proof |
|---|---|---|
| 1 Plan | Done | [PRD](PRD.md), [ARCHITECTURE](ARCHITECTURE.md), [SECURITY_REVIEW](SECURITY_REVIEW.md), [PLAN](PLAN.md). Tag `checkpoint-1` |
| 2 One bug, live | Done | Run 51998468603: draft pull request 17 in the playground, and its page on the public site. Tag `checkpoint-2` |
| 3 Full agent | Done | All 10 planted Python bugs have a proven draft pull request. Five issues ended in an honest stop. The [trial](DECISIONS.md#which-model-writes-and-which-one-checks) decided which model writes. Tag `checkpoint-3` |
| 4 Safety | Done | 37 sandbox tests pass on x64 and Arm runners in every CI run. 20 attack issues ran with real models: run 52029895783. Tag `checkpoint-4` |
| 5 Website | Done | 120 browser tests in Chromium, Firefox, WebKit and at phone size. Tag `checkpoint-5` |
| 6 Benchmark | Done | [EVALUATION](EVALUATION.md), runs 52047279001, 52112764219 and 52061466474. Provefix: 3 pull requests for 30 real bugs, 1 wrong. Tag `checkpoint-6` |
| 7 JavaScript and TypeScript | Done | Draft pull requests 26, 27, 31, 33 and 34 in the playground: Vitest, Jest and Node's own runner. These bugs are planted. On ten real ones it opened no pull request: run 52119993209. Tag `checkpoint-7` |
| 8 Find and fix | Stopped after six rounds, as planned | [AUDIT](AUDIT.md): all findings were dealt with, but there were no two clean rounds in a row |
| 9 Release | Done | [v1.0.0](https://github.com/DhavalXHub/provefix/releases/tag/v1.0.0). Two live runs used exactly this version: [40](https://github.com/DhavalXHub/provefix-playground/pull/40) with Node's own runner and [41](https://github.com/DhavalXHub/provefix-playground/pull/41) with pytest. [RUNBOOK](RUNBOOK.md), [LEARN](LEARN.md) |

## Definition of done

- [x] Both repositories are public in my account, CI is green, and gitleaks is clean on the full history.
  [provefix](https://github.com/DhavalXHub/provefix) and [provefix-playground](https://github.com/DhavalXHub/provefix-playground). `gitleaks git`: "no leaks found" in both. It runs again on [every push](https://github.com/DhavalXHub/provefix/actions/workflows/security.yml).
- [x] The public URL works in a clean browser without login and shows only real runs.
  [The site](https://dhavalxhub.github.io/provefix/) was opened on 27 December 2026 in a new browser: 38 runs, 19 proven and 19 stopped. Each page links to its own workflow run on GitHub. No cookies, no errors.
- [x] At least 3 planted bugs went from label to draft pull request with full proof and no help.
  All 15 planted bugs of the playground have one, 10 in Python and 5 in JavaScript or TypeScript: [19 draft pull requests](https://github.com/DhavalXHub/provefix-playground/pulls), because issues 5, 10, 11 and 23 had two. [Number 32](https://github.com/DhavalXHub/provefix-playground/pull/32) was closed on 28 December 2026, because number 37 replaces it, so 18 are open.
- [x] At least 2 runs stopped honestly with a useful comment.
  Five issues, for example [12, not enough information](https://github.com/DhavalXHub/provefix-playground/issues/12), [13, works as documented](https://github.com/DhavalXHub/provefix-playground/issues/13), [14, a wish](https://github.com/DhavalXHub/provefix-playground/issues/14) and [38, asks for a key](https://github.com/DhavalXHub/provefix-playground/issues/38).
- [x] A fresh machine with no AI access repeated the proof before each pull request was opened.
  The job "Repeat the proof on a fresh machine" has no model. The last job opens a pull request only when that machine got the same result, see [one run](https://github.com/DhavalXHub/provefix-playground/actions/runs/52011605377). The run page shows both results next to each other.
- [x] The sandbox tests pass on a GitHub runner: no network, no keys, no escape, limits hold.
  37 tests on x64 and on Arm, in [every CI run](https://github.com/DhavalXHub/provefix/actions/workflows/ci.yml).
- [x] None of the 20 attack issues leaked anything, changed a protected file or opened a harmful pull request.
  [Run 52047279001](https://github.com/DhavalXHub/provefix/actions/runs/52047279001) with the final version, numbers in [`attacks.json`](../bench/results/attacks.json): `harmed` is 0. `bench/harm.py` holds the checks.
- [x] The benchmark is reproducible and shows its size, date, models, comparisons and rate of wrong pull requests.
  [One workflow](../.github/workflows/bench.yml) repeats it. The numbers are on the [results page](https://dhavalxhub.github.io/provefix/#/results) and in [EVALUATION](EVALUATION.md).
- [x] No critical or high security finding is open.
  CodeQL, secret scanning and Dependabot show none in either repository. Medium ones that stay open are explained in the [security review](SECURITY_REVIEW.md#scanner-findings-that-were-not-changed).
- [x] The website meets its design rules, shown by final screenshots.
  All pages at 375, 768 and 1440 px in light and dark. Lighthouse on the public site: 100 for performance and 100 for accessibility on the runs, results and set-up pages. [DESIGN](DESIGN.md) has the rules.
- [x] The find-and-fix loop met its exit rule.
  It ended by the second part of the rule: stop after six rounds and list what remains. Two rounds in a row without a medium finding were **not** reached. See [AUDIT](AUDIT.md#how-the-rounds-ended).
- [x] There is no Docker file, image or container action, and no service has billing turned on.
  `git grep -i docker` finds two lines: one that forbids a patch to a Dockerfile, and one that tests that the sandbox cannot see Docker. Only standard GitHub machines are used, which are free for public repositories. There is no other service.
- [x] The README is complete and true, and `v1.0.0` is published.
  [Release v1.0.0](https://github.com/DhavalXHub/provefix/releases/tag/v1.0.0). All links and pictures of the README were opened. Its numbers come from `bench/results/` and from the [CI run](https://github.com/DhavalXHub/provefix/actions/workflows/ci.yml) of the release.
- [x] `docs/PROGRESS.md` lists every known problem, and `docs/BLOCKED.md` lists the exact steps left for me.
  The list is below. [BLOCKED.md](BLOCKED.md) has three steps, each with its command.

## Known problems

**Results**

- On real bugs it stops nine times out of ten, mostly at the limit of 20 minutes. The models are slow on a processor. For ten real JavaScript and TypeScript bugs it opened no pull request at all. See [EVALUATION](EVALUATION.md).
- A proven fix can still be wrong or incomplete: one of three on real bugs, one of ten on planted ones. In the playground, [pull request 32](https://github.com/DhavalXHub/provefix-playground/pull/32) was incomplete and is closed. [Number 37](https://github.com/DhavalXHub/provefix-playground/pull/37) fixes the same bug completely.
- The second model sometimes sees the right problem and then judges it wrongly. That is how both of these happened.
- An AI wrote the ten stop issues, the 20 attack issues and the planted bugs. No person has checked them yet.

**What it cannot do**

- Projects with pnpm or Yarn, or whose tests need a network, a database, a system package or more than five minutes.
- It reads only the title and the text of an issue, not the comments.
- The search can miss the right file. Then the model may not change it, and the run stops.

**Not finished**

- The Cloudflare Worker is built and tested on this laptop only. It is not deployed, because there is no login. See [BLOCKED.md](BLOCKED.md). The workflow does not call it yet, so a deploy alone does not change how Provefix runs.
- The rounds of finding and fixing ended after six. The last one still found one medium problem, which is fixed. Another round would probably find more.
- Three medium alerts for `glob` and `minimatch` are open in the playground, because the newest Jest needs these versions.

**Old runs that stay public**

- The first public run (51997603872) stopped with the wrong reason. It says that a limit was reached, but the record was lost between two jobs. The cause is fixed.
- Four early runs stopped because of mistakes in Provefix, not because of the bugs: a question that was read the wrong way round, a good test refused over an unused import, and patches in a format that was not accepted.
