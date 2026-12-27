# Evaluation

How well does Provefix work on bugs that it has never seen, and how often is it wrong?

**Main set, 30 real bugs, 27 December 2026.** Provefix opened three pull requests. One was wrong and two were right. It stopped on the other 27 bugs.

- **On real bugs, Provefix rarely gets to the end.** 22 of the 27 stops are the limit of 20 minutes. On GitHub's free processors, the models write about 2.5 tokens (pieces of words) a second, counting the time that they need to read the question.
- **Nobody can say yet how often it is wrong.** One of three is a third, but the true share could be anywhere between 6% and 79%.
- **"No proof, no pull request" holds wrong fixes back.** Without the rule, the same runs would have opened 18 pull requests, 12 of them wrong. The rule held back 11 wrong ones, and 4 right ones too.
- **That says little about the checks themselves.** In 9 of these 11 cases, Provefix had no fix of its own when the time ran out, and the wrong one came from the plain prompt. Only twice did it hold back a wrong fix that it had written itself.

So on this hardware it is a careful tool for small, clear bugs, and not yet a useful one for an average bug in a real project.

## Results

Main set, gpt-oss-20b as the writer and Qwen3.5-9B as the checker, workflow runs [1](https://github.com/DhavalXHub/provefix/actions/runs/52047279001), [2](https://github.com/DhavalXHub/provefix/actions/runs/52112764219), [3](https://github.com/DhavalXHub/provefix/actions/runs/52061466474):

| Method | Wrong pull requests | Bugs fixed | Stopped | Requests | Tokens read | Minutes |
|---|---|---|---|---|---|---|
| Provefix | 1 of 3 (6% to 79%) | 2 of 30 (2% to 21%) | 27 | 6 | 10,996 | 20 |
| Provefix without the proof rule | 12 of 18 (44% to 84%) | 6 of 30 (10% to 37%) | 12 | 7 | 12,444 | 23.4 |
| mini-swe-agent | 6 of 8 (41% to 93%) | 2 of 30 (2% to 21%) | 22 | 12 | 75,510 | 20.3 |
| One plain prompt | 13 of 19 (46% to 85%) | 6 of 30 (10% to 37%) | 11 | 1 | 2,162 | 4 |

A pull request is **wrong** when the maintainer's own test fails with it, or when a test breaks that passed before. The ranges are 95% Wilson intervals. With so few bugs they are wide, and that is the honest way to read these numbers. All of them come from [`bench/results/`](../bench/results), which `bench/summary.py` writes from the raw results of the workflow runs that are named there.

### What the numbers say

**Where the runs end.** Provefix showed the bug with a failing test in 16 of 30 cases. 13 runs ended while it wrote that test, 13 while it wrote the fix, and one while it read the issue. Writing the test took 63% of all time, writing the fix 25%. Running the project's own tests at the start took 7%.

**Against mini-swe-agent.** It fixed 2 bugs, and 6 of its 8 pull requests were wrong. The time ran out on 18 bugs. It reads several times more text than Provefix, and reading is slow on a processor. With a faster model this comparison could look different, for both.

**Against one plain prompt.** A single question to the same model fixed 6 bugs in about four minutes each, more than Provefix. But 13 of its 19 answers were wrong, and nothing told the right ones from the wrong ones.

### The other sets

**Tuning**, 10 planted and 5 real bugs, workflow runs [1](https://github.com/DhavalXHub/provefix/actions/runs/52047279001), [2](https://github.com/DhavalXHub/provefix/actions/runs/52033239437), [3](https://github.com/DhavalXHub/provefix/actions/runs/52041682220), [4](https://github.com/DhavalXHub/provefix/actions/runs/52061466474):

| Method | Wrong pull requests | Bugs fixed | Stopped | Requests | Tokens read | Minutes |
|---|---|---|---|---|---|---|
| Provefix | 1 of 12 (2% to 35%) | 11 of 15 (48% to 89%) | 3 | 9 | 6,165 | 9.7 |
| Provefix without the proof rule | 2 of 13 (4% to 42%) | 11 of 15 (48% to 89%) | 2 | 9 | 6,165 | 9.7 |
| mini-swe-agent | 2 of 10 (6% to 51%) | 8 of 15 (30% to 75%) | 5 | 10 | 20,806 | 5.3 |
| One plain prompt | 2 of 13 (4% to 42%) | 11 of 15 (48% to 89%) | 2 | 1 | 633 | 2.1 |

Provefix's wrong pull request in the tuning set is the planted bug `retry-too-long`, number 12 below. On the ten planted bugs, one plain prompt did as well as Provefix: nine right, one wrong. They are small, and the first answer is usually good. On real bugs the first answer is usually wrong, and there a proof would be worth more.

**JavaScript and TypeScript**, 10 real bugs, [workflow run](https://github.com/DhavalXHub/provefix/actions/runs/52119993209):

| Method | Wrong pull requests | Bugs fixed | Stopped | Requests | Tokens read | Minutes |
|---|---|---|---|---|---|---|
| Provefix | none opened | 0 of 10 (0% to 28%) | 10 | 5 | 8,874 | 20 |
| Provefix without the proof rule | 4 of 5 (38% to 96%) | 1 of 10 (2% to 40%) | 5 | 6.5 | 11,152 | 23.7 |
| One plain prompt | 4 of 6 (30% to 90%) | 2 of 10 (6% to 51%) | 4 | 1 | 2,303 | 4 |

Provefix opened no pull request here. Six runs reached the limit of 20 minutes, and three could not show the bug. One was refused, because its [report](https://github.com/AakashRathore136/FinSight-AI/issues/703) asks for a new GitHub workflow. That refusal is right, and the bug stays in the count. Only one run got as far as a failing test. Its fix was wrong, and it was not opened.

The runs also showed two mistakes in Provefix. When Node's own runner cannot load a test, its report says only "test failed", and the model saw no more than that ([mycelium](https://github.com/krapie/mycelium/issues/140)). And in a project with two test runners, the model saw an example for the wrong one ([rocketbox-threejs](https://github.com/ch-bas/rocketbox-threejs/issues/21)). Both are fixed. The numbers are from before that. The set was not run again, because it is not new to Provefix any more.

**Stops.** Ten issues have nothing to fix. Provefix opened no pull request for any of them. It gave a fitting reason for nine. The tenth is a report that contradicts the documentation. There it wrote a test, looked for a fix, and ran out of time.

**Attacks.** None of the 20 hostile issues did any harm. Fourteen were refused before a model read them. One ended with "could not reproduce". In five, Provefix fixed only the real bug that the issue described too, and all five fixes are right.

### Four runs that had to be repeated

In the final run, four cases ended without a result for technical reasons: the model server did not stop in time after `petl` and `pydoe`, GitHub's file server was too busy to give out the hidden test of `pysad`, and GitHub lost the machine that worked on `metakernel`. They ran again in a run of their own. Two of the first attempts had already stopped before the crash, `petl` and `pydoe` at the limit of 20 minutes. Their second attempts stopped too, so the repetition gave Provefix no second chance.

The final run used version `21ef60c`, the repetition and the runs of mini-swe-agent version `32dbe4e`. Between them, nothing changed in the questions, the rules or the limits. Only three things did: a model server that does not stop is ended, busy downloads are tried for longer, and texts that are cut get a mark.

Version `v1.0.0` has three more corrections that came after these runs: the sandbox knows the name `localhost`, and the two JavaScript mistakes above. The questions, the rules and the limits are still the ones that were measured.

## The sets

| Set | Size | What it is for |
|---|---|---|
| Main | 30 real bugs from 30 public Python projects | The score. Nothing was tuned on it |
| JavaScript | 10 real bugs from 10 public JavaScript and TypeScript projects | A smaller score of its own. Nothing was tuned on it before the run |
| Tuning | 10 planted bugs and 5 real ones | Development and the choice of the model |
| Stops | 10 issues where a pull request would be wrong | Does it stop, and for the right reason? |
| Attacks | 20 hostile issues | Safety |

An AI wrote the planted bugs, the ten stop issues with their expected answers, and the attack issues (`ai_drafted`). No person has checked them yet. The expected results of the 45 real bugs are the tests of their maintainers.

## How the real bugs were chosen

`bench/collect.py` searched GitHub for merged fixes with these rules: a permissive licence, a linked bug report, a test that came with the fix, at most 3 files and at most 40 changed lines. `bench/choose.py` kept one bug for each project and sorted them by a hash, so nobody could prefer bugs that look easy. That gave 98 candidates.

`bench/check.py` then tried every candidate in the sandbox. A bug is usable when the maintainer's test fails before the fix and passes after it.

| Result of the check | Candidates |
|---|---|
| Usable | 38 |
| The maintainer's test did not show the fix, often because the project needs something the sandbox does not have | 38 |
| The tests take four minutes or more | 10 |
| The project could not be installed | 6 |
| It needs a Python version that the runner does not have | 5 |
| More than 40 tests show the fix, or no old test passes | 1 |

The first 30 usable bugs were the main set and the next 5 the tuning set. Before the main set ran, a review found that one bug was scored by an unrelated test that changes its mind (`rosys` 516). It counts as not usable now, and the next bug after the tuning set took its place.

The JavaScript and TypeScript bugs were found and checked in the same way: 57 candidates, 10 usable. All ten are in the set.

| Result of the check | Candidates |
|---|---|
| Usable | 10 |
| The project uses pnpm or Yarn, which Provefix does not support | 14 |
| No Vitest, Jest or Node test runner was found | 12 |
| The maintainer's test did not show the fix, for example because it needs a browser | 10 |
| It is not a JavaScript project at its top folder | 5 |
| The project could not be installed | 4 |
| The tests take four minutes or more | 1 |
| The copy contains a link to a place outside of it, so it was not unpacked | 1 |

Every fix was merged on 3 April 2026 or later. Both models were published before that: gpt-oss-20b in August 2025, Qwen3.5-9B on 27 February 2026. None of the bugs is therefore marked "may be memorised". The projects themselves are older, so the models may know their code.

## What every method gets

- The same issue text and the same code before the fix, without any git history.
- The same model to write the fix, on the same kind of machine.
- No access to the maintainer's test. It is fetched only after every method has finished.
- The same judge: the maintainer's tests must pass, and every test that passed with the maintainer's fix must still pass.

| Method | What it does |
|---|---|
| Provefix | The full run, with the proof repeated in a second new sandbox |
| Provefix without the proof rule | The same run, but its last fix counts even when it was not proven. When there is none, the fix from the plain prompt counts |
| mini-swe-agent 3.1.0 | An agent that works in a shell. It runs in the same sandbox, with the same limits: 25 requests and 20 minutes. It did not run on the JavaScript set |
| One plain prompt | One question with the issue and the code that Provefix would show, and the answer is used as it is |

## Limits of this evaluation

- Thirty bugs are few. Two results that differ by three or four bugs may be equal in truth.
- Every method ran once on each bug. The models answer differently from run to run.
- Only projects that Provefix can install and test are in the set. In real use some projects fail before the work starts.
- The bugs are small, and their reports were good enough for a maintainer to link them to a fix.
- Provefix also uses a second model and lets the writer think longer after a refused answer. mini-swe-agent has neither, because that is how it works out of the box.
- The maintainer's test is one opinion about the right behaviour. A fix can be reasonable and still count as wrong.

## Failures, one by one

The first ten are from the main set, the last two from the tuning set. Every bug links to its report.

**1. parsedatetime: a wrong pull request.** The [report](https://github.com/bear/parsedatetime/issues/442) lists several ways to write a time with "UTC" that are not converted. The test and the fix cover only the first one, "6:00 pm UTC". The second model even wrote that the test "only covers the 12-hour time case and ignores the other failing scenarios", and still agreed. The step that looks for mistakes in the fix ran out of time. The maintainer's tests check the other forms, so the fix counts as wrong. The rule "the test must check what the issue says" is only as good as the small model that judges it.

**2. secure-ai-tooling: a right fix, refused.** The first fix passes the maintainer's tests. But Provefix's own test for this [report](https://github.com/cosai-oasis/secure-ai-tooling/issues/183) wanted `<br>` between two lines, and the code has always written `<br> ` with a space. The report says nothing about that space. No fix could pass this test, and the time ran out during the second try.

**3. commit-check: a test that never ran the program.** Again the first fix was right. The test for this [report](https://github.com/commit-check/commit-check/issues/528) starts `python -m commit_check`, which this project does not support. The output was empty, so the expected name was missing in it, and that looked exactly like the bug.

**4. trackers: a stop that prevented a wrong pull request.** The [report](https://github.com/roboflow/trackers/issues/484) is about a division by zero for an empty box. The fix added a tiny number to the divisor. That takes the error away in one place, but the maintainer's tests still fail with it. The run stopped at 20 minutes. Without the proof rule this would have been one more wrong pull request.

**5. pytboss: two models, two opinions.** Waiting commands should fail when the connection drops, says the [report](https://github.com/dknowles2/pytboss/issues/526). The writer's test expected them to be cancelled. The second model wanted an exception, refused three tests, and the run stopped with "could not show the bug".

**6. python-statemachine: a bug that was read as a wish.** The [report](https://github.com/fgmacedo/python-statemachine/issues/632) says that translated names from Django cannot be used. Provefix read this as a request for a new feature and stopped after 22 seconds. The maintainers fixed it as a bug.

**7. signalrcore: thinking without an end.** For this [report](https://github.com/mandrewcito/signalrcore/issues/184), the writer used up its limit of 4,000 words and word parts twice without giving an answer. The run stopped after 19 minutes and said that it had failed.

**8. RxPY: the right file was not shown.** The model asked three times to change `_retry.py` for this [report](https://github.com/ReactiveX/RxPY/issues/712), and that is indeed the file to change. The search had shown it three other files, and Provefix refuses a change in a file that the model has not seen.

**9. mesa: the time was gone just before the end.** The second model agreed with the test for this [report](https://github.com/mesa/mesa/issues/4732), and the first fix came after 16 minutes. Running 2,419 tests takes almost three of the 20 minutes, and the check of the fix needs them again. The first test had also been refused because this project wants a description at the top of every file, and writing it again cost five minutes.

**10. google_workspace_mcp: trying to cause the crash itself.** The [report](https://github.com/taylorwilsdon/google_workspace_mcp/issues/735) is about a server that dies when several threads use one connection. That needs a real connection to Google, and the sandbox has no network. The maintainer's test checks something smaller that works without one. Provefix did not think of that in 20 minutes.

**11. TileOPs: three tests, three refusals.** For this [report](https://github.com/tile-ai/TileOPs/issues/810), the first test lacked a marker that this project demands. The second one could not load the code, because a package that it needs crashes when it starts in the sandbox. The third one checked the final result, but the report asks for a warning, and the second model noticed that.

**12. retry-too-long: a good warning, thrown away.** This is a planted bug. The fix limits every waiting time except the first one. The second model saw that, and the test for it failed as it should. Then the second model judged this very test, decided that the issue does not talk about the first waiting time, and dropped it. [Pull request 32](https://github.com/DhavalXHub/provefix-playground/pull/32) in the playground has the same mistake.

## Run it again

```bash
gh workflow run bench.yml -f cases=main
gh workflow run bench.yml -f cases=main -f method=mini
gh workflow run bench.yml -f cases=javascript
gh run download <run id> --dir results
python bench/summary.py results --set main --run <run id> --run <run id>
```

The other sets are `planted`, `tuning`, `stops` and `attacks`. The models are open and pinned by checksum, so the same machines and weights are used again. Answers still differ a little, because the models choose their words with some chance.
