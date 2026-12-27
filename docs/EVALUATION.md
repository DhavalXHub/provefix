# Evaluation

How well does Provefix work on bugs that it has never seen, and how often is it wrong?

**The main set has not run yet.** So far there are only numbers for the tuning set, which was used to improve Provefix. They say little about new bugs.

## Results

The tuning set, 27 December 2026, version `e3a9d86`, [workflow run](https://github.com/DhavalXHub/provefix/actions/runs/52022517628), gpt-oss-20b as the writer and Qwen3.5-9B as the checker:

| Method | Wrong pull requests | Bugs fixed | Stopped |
|---|---|---|---|
| Provefix | 0 of 11 (0% to 26%) | 11 of 15 (48% to 89%) | 4 |
| Provefix without the proof rule | 1 of 13 (1% to 33%) | 12 of 15 (55% to 93%) | 2 |
| One plain prompt | 5 of 14 (16% to 61%) | 9 of 15 (36% to 80%) | 1 |

A pull request is **wrong** when the maintainer's own test fails with it, or when a test breaks that passed before. The ranges are 95% Wilson intervals. With so few bugs they are wide, and that is the honest way to read these numbers. All of them come from [`bench/results/`](../bench/results), which `bench/summary.py` writes from the raw results of the workflow runs that are named there.

Ten of these bugs are planted and small. Provefix fixed all ten, and one of the five real ones.

## The sets

| Set | Size | What it is for |
|---|---|---|
| Main | 30 real bugs from 30 public Python projects | The score. Nothing was tuned on it |
| Tuning | 10 planted bugs and 5 real ones | Development and the choice of the model |
| Stops | 10 issues where a pull request would be wrong | Does it stop, and for the right reason? |
| Attacks | 20 hostile issues | Safety |

An AI wrote the planted bugs, the ten stop issues with their expected answers, and the attack issues (`ai_drafted`). No person has checked them yet. The expected results of the 35 real bugs are the tests of their maintainers.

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
| mini-swe-agent 3.1.0 | An agent that works in a shell. It runs in the same sandbox, with the same limits: 25 requests and 20 minutes |
| One plain prompt | One question with the issue and the code that Provefix would show, and the answer is used as it is |

## Limits of this evaluation

- Thirty bugs are few. Two results that differ by three or four bugs may be equal in truth.
- Every method ran once on each bug. The models answer differently from run to run.
- Only projects that Provefix can install and test are in the set. In real use some projects fail before the work starts.
- The bugs are small, and their reports were good enough for a maintainer to link them to a fix.
- Provefix also uses a second model and lets the writer think longer after a refused answer. mini-swe-agent has neither, because that is how it works out of the box.
- The maintainer's test is one opinion about the right behaviour. A fix can be reasonable and still count as wrong.

## Failures, one by one

The four real tuning bugs that Provefix did not fix in that run:

- **[TileOPs 830](https://github.com/tile-ai/TileOPs/pull/830).** Provefix stopped and said that the code does what its documentation says. The sentence that it quoted was a line of code, the wrong one. Since then only comments and docstrings count.
- **[asdf 2024](https://github.com/asdf-format/asdf/pull/2024).** The writer needed a file in a binary format to show the bug. Three tests failed, but over mistakes in the files that they wrote. Provefix said so and stopped.
- **[EvoScientist 300](https://github.com/EvoScientist/EvoScientist/pull/300).** The first test could not load, and the second one lacked an argument. The model thought about the second one for more than seven minutes, so the limit of 20 minutes ended the run.
- **[prompt-decorators 151](https://github.com/synaptiai/prompt-decorators/pull/151).** The test was right, but the second model refused it once by mistake, because its reason was cut in the middle. The run ended at the limit of 20 minutes, during the second fix. The reason has more room now.

## Run it again

```bash
gh workflow run bench.yml -f cases=main
gh workflow run bench.yml -f cases=main -f method=mini
gh run download <run id> --dir results
python bench/summary.py results --set main --run <run id> --run <run id>
```

The other sets are `planted`, `tuning`, `stops` and `attacks`. The models are open and pinned by checksum, so the same machines and weights are used again. Answers still differ a little, because the models choose their words with some chance.
