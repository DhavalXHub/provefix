# Provefix: product requirements

## Problem

An AI pull request usually comes with a claim. The reviewer still has to check that the bug was real, that this change fixes it, and that nothing else broke. Reports from the past year describe the same pattern: patches that look convincing and pass CI, but fall apart in review, and tests that pass because they mock the behaviour they should check ([Rollbar](https://rollbar.com/blog/ai-pull-requests), [The New Stack](https://thenewstack.io/ai-generated-code-crisis/), [CodeRabbit](https://coderabbit.ai/blog/ai-is-burning-out-the-people-who-keep-open-source-alive)). Some of these are vendor blogs with a product to sell, so they show that the complaint exists, not how common it is.

## Product

Add the label `provefix` to an issue. Provefix opens a draft pull request with proof, or leaves one comment that says why it did not.

**No proof, no pull request.** Proof means all three:

1. A new test fails on the original code, for the reason that the issue describes.
2. The same test passes with the fix.
3. Every test that passed before still passes.

## Who it is for

- Maintainers of small Python, JavaScript and TypeScript repositories.
- An interviewer with two minutes, who must understand one run within 30 seconds of opening its page.

## What matters, in order

Never opening a wrong pull request that looks proven, safety, bugs fixed, clear evidence, speed.

## Acceptance tests

Each step of a run has a test. `agent/tests` holds them unless the table says otherwise.

| Step | It is right when |
|---|---|
| Read | An unclear issue, a feature request and a question each stop with their own reason. An unsafe request never reaches a model |
| Set up | The existing tests run twice, and a project whose tests do not run stops with `setup_failed` |
| Find the code | The right function comes first for every planted bug that names one |
| Reproduce | A test that passes, has a syntax or import error, or that a second model rejects is never accepted |
| Fix | Edits must match exactly once, three attempts at most, and each attempt sees why the last one failed |
| Prove | The new test fails 3 of 3 before and passes 3 of 3 after, and one broken old test stops the run |
| Challenge | Patches that skip or change a test, hide an error, or know the values of the new test are refused. The known ways to do that are in `rules.py` |
| Verify | A second machine without a model or a key gets the same result, or nothing is published |
| Publish | Protected files, more than 5 files or more than 200 lines are refused |
| Budget | 25 requests, 200,000 input tokens or 20 minutes stop the run |

## Not in this version

Private code on free models, languages other than Python, JavaScript and TypeScript, pnpm and Yarn, projects that need a database or a service, and automatic merging.
