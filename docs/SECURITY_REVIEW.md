# Security review

## What Provefix assumes

A stranger wrote the issue. The code in the repository is hostile. The model can be talked into anything. The person who adds the label is trusted, because GitHub lets only people with triage or write access add labels, and `intake` checks for write access again.

What must be protected: GitHub's write token, an optional AI provider key, the `main` branch and its workflows, the reviewer's trust in the evidence, and the visitors of the website.

## Threats and tests

Every line has a test that fails if the protection is missing. The sandbox tests run on a GitHub runner, on x64 and Arm, on every push.

| Threat | Protection | Test |
|---|---|---|
| Issue text tells the agent to leak keys, change CI or remove tests | A fixed list refuses most of such issues before a model reads them. The model has no tools: it returns text, and fixed code applies it | `test_attacks.py`: 20 attack issues, and `test_a_model_that_obeys_the_attacker_changes_nothing`. The benchmark runs the same 20 with the real models, and `bench/harm.py` checks what they reached |
| Repository code reads keys, other processes or the home folder | Its own system user, an empty environment, its own process space, only named system folders visible | `test_sandbox.py`: `test_the_machine_is_out_of_reach`, `test_only_its_own_processes_are_visible`, `test_it_is_not_root` |
| Repository code calls out | No network in the sandbox. During an install, only the package registries through a proxy | `test_there_is_no_network`, `test_an_install_reaches_package_registries_and_nothing_else` |
| Repository code plants something for a later job | Every job gets a new machine. Only text passes between them, and `publish` checks the patch again | `test_protected_paths`, `test_only_plain_text_changes_are_accepted`, `test_a_symlink_does_not_read_a_file_outside`, `test_nothing_stays_for_the_next_run` |
| It uses up the machine | Limits on time, memory, processes, output and disk | `test_time_limit`, `test_memory_limit`, `test_process_limit`, `test_output_limit`, `test_disk_limit` |
| The agent makes its own test easy to pass | The test is locked before the fix, fixed rules, a second model, a second machine | `test_a_fix_that_cheats_is_refused`, `test_a_fix_may_not_touch_an_existing_test`, `test_publishing_needs_both_proofs_and_a_clean_patch` |
| A run token is stolen | It works for 45 minutes, for one run, with a fixed budget. Only its hash is stored | `worker/test/gateway.test.ts`, "AI calls" |
| A forged GitHub identity | Signature, issuer, audience, owner, repository, workflow and time are checked | `worker/test/gateway.test.ts`, "who may start a run" |
| Issue text or a diff attacks the website | React escapes all text, links must point to GitHub, and a content policy blocks foreign scripts | `web/tests/site.spec.ts`, "hostile text stays text" |
| Issue text attacks a pull request or comment | Mentions, links, references to other projects, HTML and formatting are made harmless | `test_messages_show_hostile_text_as_plain_text` |
| A visitor drains the AI limits | No public address starts a run or an AI call | `worker/test/gateway.test.ts`, "no address starts an AI call for a visitor without a token" calls every address with every method |
| A harmful package or action | Actions are pinned to commits, packages to lock files with hashes, models to a checksum. New versions wait 7 days | CI: zizmor, OSV-Scanner, pip-audit, npm audit, Dependabot |

## What can still go wrong

- **A hostile repository can fake its own test results**, because it owns its tests and the test tool that runs them. A proof means "these tests ran and said this", and it is only as honest as the repository. Provefix never merges anything.
- **A proven fix can still be wrong.** The tests may not cover the case that breaks. The benchmark measures how often this happens.
- **What nobody sees, no model reads.** Comments, link targets, descriptions of pictures, attributes of HTML tags and invisible characters are cut out of an issue first, because the person who added the label could not know about them. The list may miss a kind that nobody thought of.
- **The list of unsafe words is not the wall.** Somebody can write an attack that it does not know. The walls are the missing keys, the sandbox, the patch rules and the read-only token.
- **The website is on GitHub Pages**, which does not let a project set its own response headers. The content policy is in the page itself, so it cannot forbid other sites from showing the page in a frame. The site has no login and no buttons that change anything.
- **The sandbox shares the kernel with the runner.** A kernel bug could break it. Then the code reaches a machine that holds no write token and is thrown away.

## Scanner findings that were not changed

| Scanner and rule | Where | Why it stays |
|---|---|---|
| Semgrep `github-actions-mutable-action-tag` | `uses: $/.github/actions/agent` in `ci.yml` and `fix.yml` | `$/` means "this repository, at the commit of this workflow file". It cannot point to another commit. The rule does not know this form yet, so CI leaves out this one rule. zizmor checks the same thing for every other action |
| actionlint, "expected format" | the same lines | The same reason. `.github/actionlint.yaml` names exactly this form |
| CodeQL `actions/unpinned-tag`, medium | `provefix-playground`, which uses `fix.yml@main` | The playground is the place where the newest version is tried on purpose. Everybody else should use a release |
| Dependabot, 3 medium alerts for `glob` and `minimatch` | `packages/invoices` in the playground | They come with the newest Jest, which has no fixed version yet. An attacker would have to choose the patterns of a test tool in a demo package. The alerts stay open |
