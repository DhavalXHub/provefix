import { useCallback } from "react";

import { LoadProblem, Notice } from "@/components/notice";
import { ProofLine } from "@/components/proof-line";
import { RunList } from "@/components/run-list";
import { Skeleton } from "@/components/ui/skeleton";
import { loadRun, loadRuns, useLoaded } from "@/data/api";
import type { RunSummary } from "@/data/types";
import { stations, verdict } from "@/lib/words";

export function RunsPage() {
  const runs = useLoaded(loadRuns);
  return (
    <div className="space-y-12">
      <h1 className="max-w-[24ch] text-2xl sm:text-3xl">
        Provefix fixes a labelled GitHub issue and proves the fix before it opens a pull request.
      </h1>
      {runs.state === "loading" && (
        <div role="status" className="space-y-4">
          <span className="sr-only">Loading the runs</span>
          <Skeleton className="h-96 w-full sm:h-72" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      )}
      {runs.state === "failed" && <LoadProblem kind={runs.kind === "busy" ? "busy" : "down"} retry={runs.retry} />}
      {runs.state === "ready" && <RunsView runs={runs.data} />}
    </div>
  );
}

function RunsView({ runs }: { runs: RunSummary[] }) {
  const latest = runs.find((run) => run.status === "proven");
  if (runs.length === 0) {
    return (
      <Notice title="No runs yet">
        <p>
          A run appears here when it ends.{" "}
          <a className="link" href="#/set-up">
            Set up Provefix
          </a>{" "}
          in a repository to start one.
        </p>
      </Notice>
    );
  }
  return (
    <>
      {latest && <LatestProof summary={latest} />}
      <section className="space-y-4">
        <h2 className="text-xl">All runs</h2>
        <RunList runs={runs} />
      </section>
    </>
  );
}

function LatestProof({ summary }: { summary: RunSummary }) {
  const load = useCallback((signal: AbortSignal) => loadRun(summary.id, signal), [summary.id]);
  const run = useLoaded(load);
  return (
    <section className="space-y-6 border-t-2 border-rule pt-5">
      <div className="space-y-1">
        <p className="text-muted-foreground">Latest proven fix</p>
        <h2 className="text-xl break-words sm:text-2xl">
          <a className="underline-offset-4 hover:underline" href={`#/runs/${encodeURIComponent(summary.id)}`}>
            {summary.title}
          </a>
        </h2>
        {run.state === "ready" && <p className="max-w-[70ch]">{verdict(run.data)}</p>}
      </div>
      {run.state === "loading" && <Skeleton className="h-28 w-full" />}
      {run.state === "ready" && <ProofLine stations={stations(run.data)} />}
      <p>
        <a className="link inline-flex min-h-11 items-center" href={`#/runs/${encodeURIComponent(summary.id)}`}>
          See the test, the change and the output
        </a>
      </p>
    </section>
  );
}
