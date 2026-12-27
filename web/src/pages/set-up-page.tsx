import type { ReactNode } from "react";

import { Output } from "@/components/output";

const WORKFLOW = `name: Provefix

on:
  issues:
    types: [labeled]

permissions: {}

jobs:
  provefix:
    if: github.event.label.name == 'provefix'
    permissions:
      contents: write
      issues: write
      pull-requests: write
    uses: DhavalXHub/provefix/.github/workflows/fix.yml@v1.0.0`;

const FOLDER = `    with:
      folder: path/to/project`;

export function SetUpPage() {
  return (
    <div className="space-y-12">
      <header className="space-y-3">
        <h1 className="text-2xl sm:text-3xl">Set up Provefix in your repository</h1>
        <p className="max-w-text text-lg">
          It works in public repositories with Python, JavaScript or TypeScript code that already has some passing tests. It needs no
          key and costs nothing.
        </p>
      </header>
      <ol className="space-y-10">
        <Step number={1} title="Add the workflow">
          <p>
            Save this file as <code className="font-mono">.github/workflows/provefix.yml</code>.
          </p>
          <Output label="Workflow file" text={WORKFLOW} whole />
          <p>
            The tests can run with pytest, Vitest, Jest or Node’s own test runner. If the project is not at the top of the repository, add
            its folder below the last line:
          </p>
          <Output label="Setting for a project in a folder" text={FOLDER} whole />
        </Step>
        <Step number={2} title="Let Actions open pull requests">
          <p>
            In the repository, open Settings, Actions, General. Under “Workflow permissions”, tick “Allow GitHub Actions to create and
            approve pull requests”. New repositories have this switched off.
          </p>
        </Step>
        <Step number={3} title="Create the label">
          <p>
            Create an issue label with the name <code className="font-mono">provefix</code>, and add it to a bug report. Only people who
            can write to the repository can start a run. A run takes about 5 to 20 minutes. The pull request or the comment links to
            the workflow run, which shows every step. This website lists only the runs of the demo project.
          </p>
        </Step>
      </ol>
      <section className="grid gap-10 md:grid-cols-2">
        <div className="space-y-3">
          <h2 className="text-xl">What it can do</h2>
          <ul className="list-disc space-y-2 pl-5">
            <li>Read the code and the labelled issue</li>
            <li>
              Push a branch that starts with <code className="font-mono">provefix/</code> and open one draft pull request
            </li>
            <li>Leave one comment on the issue when it stops</li>
            <li>
              Save a public record of the run on the branch <code className="font-mono">provefix-runs</code>
            </li>
          </ul>
        </div>
        <div className="space-y-3">
          <h2 className="text-xl">What it cannot do</h2>
          <ul className="list-disc space-y-2 pl-5">
            <li>Merge anything</li>
            <li>Change workflows, dependencies, lockfiles, hooks or hidden files</li>
            <li>Change more than 5 files or 200 lines</li>
            <li>Give your repository’s code a key, or access to the network. Only while it is installed, it can reach the package registries</li>
          </ul>
        </div>
      </section>
      <section className="space-y-3">
        <h2 className="text-xl">Your own model</h2>
        <p className="max-w-text">
          By default, two open models run on GitHub’s machine. To use a provider with an OpenAI-compatible address instead, pass{" "}
          <code className="font-mono">model_base_url</code>, <code className="font-mono">writer</code> and{" "}
          <code className="font-mono">checker</code> as inputs, and the key as the secret{" "}
          <code className="font-mono">model_api_key</code>.
        </p>
        <p className="max-w-text">
          Do not use free models from a provider on private code. Free providers may keep your prompts and learn from them. Run records
          are public too, and they contain the issue, parts of the code and the test output.
        </p>
      </section>
      <section className="space-y-3">
        <h2 className="text-xl">Before you trust it</h2>
        <p className="max-w-text">
          A repository owns its tests, so hostile code can fake its own test results. Provefix never merges anything. Read the pull
          request before you do.
        </p>
      </section>
    </div>
  );
}

function Step({ number, title, children }: { number: number; title: string; children: ReactNode }) {
  return (
    <li className="space-y-3">
      <h2 className="text-xl">
        {number}. {title}
      </h2>
      <div className="max-w-2xl space-y-3 [&>p]:max-w-text">{children}</div>
    </li>
  );
}
