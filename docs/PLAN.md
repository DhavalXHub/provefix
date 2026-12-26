# Plan

The order of the work and what ends each phase. [PROGRESS.md](PROGRESS.md) says how far it is.

| Phase | Work | It ends when |
|---|---|---|
| 1 Plan | Facts, requirements, design, threat model, repositories, CI | Every step has an acceptance test, and the free limits are enough on paper |
| 2 One bug, live | Sandbox, draft pull request and models tried on a real runner. Playground with 10 planted bugs. Website | The public site shows a real run with full proof |
| 3 Full agent | Every step, replay, budgets, stop reasons, model trial | 3 planted bugs proven and 2 honest stops, without help |
| 4 Safety | Every test in the security review | All pass on a GitHub runner |
| 5 Website | Four views, every state, browser tests, load test | Three browsers pass, Lighthouse gives 90 for performance and 95 for accessibility |
| 6 Benchmark | Real bugs, comparisons, failures explained | One workflow repeats the results, and the website shows them |
| 7 JavaScript and TypeScript | Vitest, Jest, Node's test runner | 2 proven pull requests, and the Python results are unchanged |
| 8 Find and fix | Full rounds of testing and review, written down in `AUDIT.md` | Two rounds in a row find nothing critical, high or medium |
| 9 Release | README, runbook, learning notes, `v1.0.0` | A clean browser passes every check on the public site |

## Do the free limits last?

| Resource | One run uses | Free limit |
|---|---|---|
| GitHub runners | about 15 minutes over four machines | No limit on minutes for public repositories. At most 4 runs at once, by our own rule |
| Model | about 6,000 tokens | None. The model runs on the runner |
| GitHub API | about 20 requests | 1,000 an hour for each repository |
| Website | 1 small file per run | 100 GB a month and 1 GB of files on GitHub Pages |

A benchmark of 30 bugs with four methods is 120 jobs. With 4 at once and 15 minutes each, it takes about 8 hours.
