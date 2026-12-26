# Architecture

```mermaid
flowchart TD
  label[Issue gets the label provefix] --> intake
  subgraph actions [GitHub Actions in the repository that has the issue]
    intake[1. intake<br>checks who added the label] --> work[2. work<br>agent and model, code in the sandbox]
    work --> verify[3. verify<br>fresh machine, no model, no key]
    verify --> publish[4. publish<br>draft pull request or one comment]
  end
  publish --> runs[(provefix-runs branch<br>one JSON file per run)]
  runs --> site[Website on GitHub Pages]
```

| Job | GitHub permissions | Runs repository code | Holds a key |
|---|---|---|---|
| intake | read | No | No |
| work | read | Only in the sandbox | No. An optional provider key stays in the agent process |
| verify | read | Only in the sandbox | No |
| publish | write to contents, issues and pull requests | Never | Only GitHub's own token |

Only text passes between jobs: the issue, the patch, the test results and the run record. `publish` checks the patch again, because hostile code ran on the machines before it.

## Quality targets

| Quality | Target | How it is checked |
|---|---|---|
| Correctness | No pull request without three complete checks on two machines | `Proof.complete`, tested in `agent/tests` |
| Safety | Repository code reaches no network, key, other process or file outside its folder | `agent/tests/test_sandbox.py` on GitHub runners |
| Cost | Zero | No paid service exists in the design |
| Time | After 20 minutes, no model is asked any more. The tests of a last fix can take a few minutes longer | `Budget`, `timeout-minutes` in `fix.yml` |
| Recovery | A run can be replayed without a model, as long as each question got a usable answer | `provefix replay` |

## Decision records

### 1. GitHub Actions is the outer wall, bubblewrap the inner one

**Context.** Repository code is hostile, and Docker is not allowed. **Decision.** Each job gets a fresh GitHub machine. On it, repository code runs as its own system user in bubblewrap, inside a systemd unit with limits on memory, processes, time and CPU, on a disk image with a fixed size. **Consequence.** The sandbox works only on Linux runners, so the laptop never runs repository code. Two walls have to fail before anything leaks, and the job that runs code has no write permission.

### 2. Open models on the runner

**Context.** No provider key and no Cloudflare login were available. **Decision.** The work job downloads pinned open models and serves them with llama.cpp on the runner. A provider with an OpenAI-compatible address can be used instead. **Consequence.** A run needs no key and has no daily limit on tokens. In return it is slow, so prompts must stay small, and small models fix fewer bugs. See [DECISIONS.md](DECISIONS.md) for the measurements.

### 3. Rules find the code, not a model

**Context.** The model reads about 20 tokens a second. **Decision.** Stack traces, quoted names, error text and shared words rank the functions that tree-sitter finds. The model sees only the best ones. **Consequence.** A prompt needs about 1,000 tokens, and the reason for each choice can be explained. An issue that names nothing concrete stops the run.

### 4. The test is written first and then locked

**Context.** A model that writes the fix and the test together can make them agree about something wrong. **Decision.** The test must fail before a fix is asked for, a different model must agree with it, and no later step can change it. **Consequence.** Some real bugs are given up because the small checker rejects a good test. That is the cheaper mistake.

### 5. Run records are files on a branch

**Context.** The website must show real runs without a database login. **Decision.** `publish` adds one JSON file per run to the branch `provefix-runs` of the repository with the issue. The website reads these files. **Consequence.** No server is needed, and anybody can check the raw record. The Cloudflare Worker serves the same paths from D1, so the website does not change when it is deployed.
