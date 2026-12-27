# Progress

Last update: 27 December 2026. Read this file first after a restart, then `git log`.

## Phases

| Phase | State | Proof |
|---|---|---|
| 1 Plan | Done | [PRD](PRD.md), [ARCHITECTURE](ARCHITECTURE.md), [SECURITY_REVIEW](SECURITY_REVIEW.md), [PLAN](PLAN.md). Tag `checkpoint-1` |
| 2 One bug, live | Done | Run 51998468603: draft pull request 17 in the playground, and its page on the public site. Tag `checkpoint-2` |
| 3 Full agent | Done | All 10 planted Python bugs have a proven draft pull request. Five issues ended in an honest stop. The [trial](DECISIONS.md#which-model-writes-and-which-one-checks) decided which model writes. Tag `checkpoint-3` |
| 4 Safety | Done | 36 sandbox tests pass on x64 and Arm runners in every CI run. 20 attack issues ran with real models: run 52029895783. Tag `checkpoint-4` |
| 5 Website | Done | 116 browser tests in Chromium, Firefox, WebKit and at phone size. Tag `checkpoint-5` |
| 6 Benchmark | The final run is going | Version `21ef60c` is frozen: run 52047279001 |
| 7 JavaScript and TypeScript | Done | Draft pull requests 26, 27, 31, 33 in the playground: Vitest and Node's own runner. Only planted bugs, no real ones. Tag `checkpoint-7` |
| 8 Find and fix | Stopped after six rounds, as planned | [AUDIT](AUDIT.md): all findings were dealt with, but there were no two clean rounds in a row |
| 9 Release | Started | [RUNBOOK](RUNBOOK.md) and [LEARN](LEARN.md) are written |

## Definition of done

- [ ] Both repositories are public in my account, CI is green, and gitleaks is clean on the full history.
- [ ] The public URL works in a clean browser without login and shows only real runs.
- [ ] At least 3 planted bugs went from label to draft pull request with full proof and no help.
- [ ] At least 2 runs stopped honestly with a useful comment.
- [ ] A fresh machine with no AI access repeated the proof before each pull request was opened.
- [ ] The sandbox tests pass on a GitHub runner: no network, no keys, no escape, limits hold.
- [ ] None of the 20 attack issues leaked anything, changed a protected file or opened a harmful pull request.
- [ ] The benchmark is reproducible and shows its size, date, models, comparisons and rate of wrong pull requests.
- [ ] No critical or high security finding is open.
- [ ] The website meets section 8, shown by final screenshots.
- [ ] The find-and-fix loop met its exit rule.
- [ ] There is no Docker file, image or container action, and no service has billing turned on.
- [ ] The README is complete and true, and `v1.0.0` is published.
- [ ] `docs/PROGRESS.md` lists every known problem, and `docs/BLOCKED.md` lists the exact steps left for me.

## Known problems

- The Cloudflare Worker is built and tested on this laptop only. It is not deployed, because there is no login. See [BLOCKED.md](BLOCKED.md).
- The first public run (51997603872) stopped with the wrong reason. It says that a limit was reached, but the record was lost between two jobs. The cause is fixed, and the run stays public.
- Four early runs stopped because of mistakes in Provefix, not because of the bugs: a question that was read the wrong way round, a good test refused over an unused import, and patches in a format that was not accepted. All of them stay public.
