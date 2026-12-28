# How Provefix works, in simple words

Read this from top to bottom once. Each part names the file to open next to it.

## The idea

An AI model can write a fix for a bug in seconds. It cannot tell you whether the fix is right, and it sounds equally sure when it is wrong. So Provefix never trusts the model. It treats every answer as a guess and lets a computer check it.

The check is the one that a careful developer would do:

1. Write a test that fails because of the bug.
2. Change the code.
3. See the same test pass.
4. See that nothing else broke.

If all four are true, twice, on two different machines, there is a pull request. If not, there is a comment that says how far it got.

## One run, step by step

| Step | What happens | File |
|---|---|---|
| 1. Somebody adds the label | GitHub starts the workflow. The first job checks that this person may write to the repository | `.github/workflows/fix.yml`, `intake` in `agent/src/provefix/cli.py` |
| 2. Is the issue safe? | A fixed list refuses issues that ask for secrets, workflow changes and so on. No model reads them | `safety.py` |
| 3. What does it report? | A model says whether this is a bug, a wish, a question or unclear, and what the right and the wrong result are | `questions.py`, `_read` in `pipeline.py` |
| 4. Can the project run? | It finds the test tool, installs the project in the sandbox and runs the old tests twice. Tests that change their mind do not count | `project.py`, `prove.py` |
| 5. Where is the bug? | Names in the issue are compared with the functions in the code. This is a search, not a model | `code.py`, `locate.py` |
| 6. The failing test | The first model writes a test. It must fail three times, for the reason in the issue. A second model checks that it tests what the issue says | `_reproduce` in `pipeline.py` |
| 7. The fix | The first model writes a patch. Fixed rules refuse patches that touch tests, skip something or answer with a value from the test. They know the usual tricks, not every one, which is why step 9 exists | `_fix` in `pipeline.py`, `rules.py`, `patch.py`, `edits.py` |
| 8. The proof | The new test passes three times, and every old test that passed still passes | `prove.py` |
| 9. The attack | The second model looks for a case that the patch gets wrong. If a test confirms one, the fix goes back to step 7 | `_challenge` in `pipeline.py` |
| 10. Once more | A new machine without any model repeats step 6 and step 8 | `check_again` in `cli.py` |
| 11. The result | The last job checks the patch again and opens a draft pull request, or leaves one comment | `publish.py`, `words.py`, `github.py` |

`pipeline.py` is the file to read first. It is the whole run in order.

## The sandbox

The code of a repository is a program from a stranger, and its tests can do anything. So it runs in a closed box: another user, no network, no keys, only its own files, and limits on time, memory, processes and disk. The box is made of parts that every Linux has: `systemd-run` for the limits and `bubblewrap` for the walls.

Open `sandbox.py` and `setup-sandbox.sh`. Then open `agent/tests/test_sandbox.py`: it plays the attacker and tries each wall.

## Why four jobs

Each job runs on a new machine and has only the rights that it needs. The job that runs strange code cannot write to GitHub. The job that can write to GitHub never runs strange code. Between them goes only text, and the last job does not believe it: it checks everything again.

## The models

Two open models run on GitHub's own machine, so there is no key and no bill. One writes, the other checks. They must be different, because a model finds its own mistakes convincing. Only one fits in memory at a time, which is why a run takes several minutes.

Open `local_models.py` and `local-models.json`. `models.py` puts every model behind one small interface with a budget, and writes down each question and answer. That record is why a run can be repeated later without a model.

## The website

It is a static page that reads the run records from GitHub. It has no server and no login. Open `web/src/data/api.ts` for the loading, `web/src/pages/run-page.tsx` for the main screen, and `web/src/lib/words.ts` for the sentences.

## The gateway

A small Cloudflare Worker that is meant to let a run use a hosted model without a stored key: GitHub signs a note that says "this is that workflow", and the gateway checks the signature and hands out a token for one run. It is built and tested, but not deployed, and the workflow does not call it yet. Open `worker/src/index.ts` and `worker/src/identity.ts`.

## The benchmark

It answers one question: when Provefix opens a pull request, how often is it wrong? It uses real bugs that somebody already fixed, hides the maintainers' tests, and lets them judge the result. Open `bench/run.py`, then [EVALUATION.md](EVALUATION.md).

## Words worth knowing

- **Flaky test:** a test that sometimes fails without a reason.
- **Prompt injection:** text that tries to give orders to a model. Here it can come from an issue or from code.
- **OIDC:** the way in which GitHub proves to another service which workflow is calling.
- **Wilson range:** how far a percentage from a small sample could be off.
