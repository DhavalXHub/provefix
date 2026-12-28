# Runbook

What to do when something is wrong, or when something must change. Each step says when it was last tried.

## Where things are

| Part | Where | Look here first |
|---|---|---|
| Website | GitHub Pages, from the workflow "Website" | `gh run list --workflow pages.yml` |
| Run records | Branch `provefix-runs` of the repository that was fixed | `index.json` on that branch |
| Agent | Workflow "Provefix" in the repository with the issue | The log of the job "Write a test and a fix" |
| Gateway | Not deployed, see [BLOCKED.md](BLOCKED.md) | |

## Stop Provefix at once

- **One run:** open the run under Actions and choose "Cancel workflow". Nothing is published, because the job that publishes is the last one.
- **All new runs in a repository:** `gh workflow disable provefix.yml -R <owner>/<repository>`. `gh workflow enable` brings it back.
- **Everywhere:** there is no such switch, on purpose. Every repository names the version that it uses, so nothing that happens in this repository can change what runs in another one. Disable the workflow in each of them.

## The website is broken

Put the version before back. This took 48 seconds on 27 December 2026, and the way forward took the same.

```powershell
gh run list -R DhavalXHub/provefix --workflow pages.yml --limit 5
```

```powershell
gh run rerun <id of the last good run> -R DhavalXHub/provefix
```

Then revert the bad commit, so that the next push does not bring it back:

```powershell
git revert <commit>
```

## The run records are damaged

Each run is one commit on `provefix-runs`, so a damaged file comes back with a revert. Tried on a copy on 27 December 2026: a deleted index and a deleted record came back without a difference.

```powershell
git clone --branch provefix-runs https://github.com/DhavalXHub/provefix-playground restore
```

```powershell
git -C restore revert --no-edit <the commit that did the damage>
```

```powershell
git -C restore push
```

If only `index.json` is gone, the next run writes a new one, but that one starts with a single entry. Revert instead.

## A run ends with "Something in Provefix itself broke"

1. Open the workflow run from the run's page.
2. Read the end of the log of "Write a test and a fix".
3. Repeat the run from its record. The models are not asked again, and the tests really run. It takes about two minutes:

```powershell
gh workflow run replay.yml -R DhavalXHub/provefix -f run=<number of the workflow run>
```

A replay needs the version of the agent that made the record. After a change to a question it stops with "the question is not the recorded one", which is right.

## A new version

1. Publish a release here, with a new tag. Never move an old tag.
2. In the playground, put the full hash of that commit into `.github/workflows/provefix.yml`, with the version behind it as a comment.
3. Add the label `provefix` to one planted issue and wait for its draft pull request.

To go back, put the old hash there again.

## A model must change

`agent/src/provefix/local-models.json` holds the address and the checksum of each model file. Change both together: a file with another checksum is refused. The defaults for the two roles are in `.github/workflows/fix.yml`. Run the tuning set again before the change reaches `main`:

```powershell
gh workflow run bench.yml -f cases="planted:split-evenly planted:weekend-start" -f writer=<name>
```

## A dependency has a security problem

Dependabot opens a pull request, and the workflow "Security" turns red. Merge the update when CI is green. If there is no fixed version, note it in [SECURITY_REVIEW.md](SECURITY_REVIEW.md) with the reason why it can wait, or remove the package.

## A secret was committed

There is no secret in this project today. If one is ever added and leaks: revoke it at the provider first, then remove it from the code. Removing it from the git history does not help, because copies exist.

## Use another model provider, or replace its key

The key is a secret of the repository that uses Provefix, never a file. A new value replaces the old one:

```powershell
gh secret set MODEL_API_KEY -R <owner>/<repository>
```

`gh` asks for the value, so it does not end up in the history of the shell. The workflow passes it on as `model_api_key`, together with `model_base_url`. Delete the old key at the provider. If the provider refuses a key, the run stops with "The AI provider refused the key."

## Gateway: deploy, back up, restore, switch off

The gateway has never been deployed, because no Cloudflare account is connected. What stands in the way is in [BLOCKED.md](BLOCKED.md). It must stay on the free Workers plan. All commands run in `worker/`.

A deploy puts the gateway and a second copy of the website online. It does not change how Provefix runs, because `fix.yml` does not call the gateway yet.

**Deploy.** Sign in, create the database, put the printed id into `wrangler.jsonc` in place of the zeros, then deploy. If the second command offers to change `wrangler.jsonc` itself, answer no, because the entry is already there. The last command builds the website, creates the tables and uploads everything:

```powershell
npx wrangler login
```

```powershell
npx wrangler d1 create provefix
```

```powershell
npm run deploy
```

Then open `/health` at the printed address. It must answer `{"ok":true,"ai":true}`. On 28 December 2026 all of this was rehearsed without an account: the tables were created in a local database, every address answered as it should, and `wrangler deploy --dry-run` passed.

**Roll back.** `npx wrangler rollback` puts the version before back. Not tried yet.

**Back up and restore.** Tried on 27 December 2026 with two local databases: every row came back. With `--remote` instead of `--local` the same commands work on the real one.

```powershell
npx wrangler d1 export provefix --remote --output backup.sql
```

```powershell
npx wrangler d1 execute provefix --remote --file backup.sql
```

The backup creates the tables too, so it needs an empty database.

**Switch off all AI calls.** Set `AI_ENABLED` to `"false"` in `worker/wrangler.jsonc` and deploy again. A test checks that no call gets through after that.
