# Steps only the owner can do

| What | Why it is blocked | What to do | What happens until then |
|---|---|---|---|
| Rename the folder to `provefix` | Windows: "The process cannot access the file because it is being used by another process." The app has it open | Close the app, then run `Rename-Item 'D:\New folder (4)' provefix` in PowerShell | The project works in the old folder |
| Cloudflare Worker and D1 | `wrangler whoami`: "You are not authenticated." | Run `npx wrangler login`, then follow the section "Gateway" of [RUNBOOK](RUNBOOK.md) | The website is on GitHub Pages and the models run on the runner |
| NVIDIA and OpenRouter keys | `.env.local` does not exist | Copy `.env.example` to `.env.local` and fill in the keys | Open models on the runner do the work |
