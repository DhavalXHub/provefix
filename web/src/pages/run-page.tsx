import { ArrowUpRight } from "lucide-react";
import { type ReactNode, useCallback, useEffect } from "react";

import { Diff } from "@/components/diff";
import { InlineCode, IssueText } from "@/components/issue-text";
import { LoadProblem, Notice } from "@/components/notice";
import { Output } from "@/components/output";
import { ProofLine } from "@/components/proof-line";
import { RunSteps } from "@/components/run-steps";
import { Status } from "@/components/status";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { loadRun, useLoaded } from "@/data/api";
import type { PublicRun } from "@/data/types";
import { parseDiff } from "@/lib/diff";
import { count, day, duration, firstError, githubLink, stations, stopWords, verdict } from "@/lib/words";

export function RunPage({ id }: { id: string }) {
  const load = useCallback((signal: AbortSignal) => loadRun(id, signal), [id]);
  const run = useLoaded(load);
  if (run.state === "loading") return <LoadingRun />;
  if (run.state === "failed") {
    return run.kind === "missing" ? (
      <Notice title="There is no run with this address" alone>
        <p>
          The address may be wrong, or the run is still going. A run appears here when it ends.{" "}
          <a className="link" href="#/">
            See all runs
          </a>
        </p>
      </Notice>
    ) : (
      <LoadProblem kind={run.kind} retry={run.retry} alone />
    );
  }
  return <RunView run={run.data} />;
}

export function RunView({ run }: { run: PublicRun }) {
  const { record, second } = run;
  const proven = record.status === "proven";
  const files = parseDiff(record.patch);
  const change = files.filter((file) => file.path !== record.test_path);
  const test = files.filter((file) => file.path === record.test_path);
  const pullRequest = githubLink(run.pull_request);
  const comment = githubLink(run.comment);
  const workflowRun = githubLink(run.workflow_run);
  const issueUrl = githubLink(`https://github.com/${record.issue.repository}/issues/${record.issue.number}`);

  useEffect(() => {
    document.title = `${record.issue.title} - Provefix`;
  }, [record.issue.title]);

  return (
    <article className="space-y-12">
      <header className="space-y-6">
        <div className="space-y-2">
          <p className="text-sm text-muted-foreground">
            <a className="link" href={issueUrl}>
              {record.issue.repository} issue {record.issue.number}
            </a>
            {", "}
            {day(record.started_at)}
            {run.planted && ". This issue was written to test Provefix."}
          </p>
          <h1 className="text-2xl break-words sm:text-3xl">{record.issue.title}</h1>
        </div>
        <div className="border-t-2 border-rule pt-5">
          <Status proven={proven} className="text-xl" />
          <p className="mt-1 max-w-text text-lg">{verdict(run)}</p>
          {!proven && <p className="mt-2 max-w-text break-words">{record.stop_detail}</p>}
          {!proven && record.help_wanted && (
            <p className="mt-2 max-w-text break-words">What would help: {record.help_wanted}</p>
          )}
          {proven && !pullRequest && (
            <p className="mt-2 max-w-text">
              GitHub did not let Provefix open the pull request. The comment on the issue says what to do.
            </p>
          )}
        </div>
        <ProofLine stations={stations(run)} />
        <p className="flex flex-wrap items-center gap-x-6 gap-y-3">
          {pullRequest && (
            <Button asChild className="h-11 px-5 text-base">
              <a href={pullRequest}>
                Review the pull request
                <ArrowUpRight aria-hidden />
              </a>
            </Button>
          )}
          {comment && (
            <a className="link inline-flex min-h-11 items-center" href={comment}>
              Read the comment on the issue
            </a>
          )}
          {workflowRun && (
            <a className="link inline-flex min-h-11 items-center" href={workflowRun}>
              See the workflow on GitHub
            </a>
          )}
        </p>
      </header>

      {proven && (
        <>
          <Section title="The new test fails on the original code">
            {test.map((file) => (
              <Diff key={file.path} file={file} />
            ))}
            <p>It fails like this:</p>
            <Output label="Error of the new test on the original code" text={firstError(record)} />
          </Section>
          <Section title="The change">
            <p className="max-w-text break-words"><InlineCode text={record.change} /></p>
            {change.map((file) => (
              <Diff key={file.path} file={file} />
            ))}
          </Section>
          <Section title="Both machines">
            <Machines run={run} />
          </Section>
        </>
      )}

      <Section title="The issue">
        <IssueText text={record.issue.body} />
      </Section>

      {proven && record.unchecked.length > 0 && (
        <Section title="What was not checked">
          <ul className="max-w-text list-disc space-y-1 pl-5">
            {record.unchecked.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="Every step">
        <p className="text-muted-foreground">
          {duration(record.seconds)}, {count(record.usage.requests, "model request")},{" "}
          {count(record.usage.input_tokens + record.usage.output_tokens, "token")}.{" "}
          {record.models.writer && `The model that writes: ${record.models.writer}. `}
          {record.models.checker && `The one that checks: ${record.models.checker}.`}
        </p>
        {record.steps.length > 0 ? <RunSteps steps={record.steps} /> : <p>{stopWords(record.stop_reason)}.</p>}
      </Section>
      {proven && !second && <p role="note">The second machine did not report a result.</p>}
    </article>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-4">
      <h2 className="text-xl">{title}</h2>
      {children}
    </section>
  );
}

function Machines({ run: { record, second } }: { run: PublicRun }) {
  const rows = [
    ["New test, original code", (p: NonNullable<typeof second>) => `Failed ${p.before.length} of ${p.before.length}`],
    ["New test, with the change", (p: NonNullable<typeof second>) => `Passed ${p.after.length} of ${p.after.length}`],
    ["Older tests that still pass", (p: NonNullable<typeof second>) => `${p.still_passing} of ${p.passed_before}`],
    ...(record.proof?.checks?.length
      ? [
          [
            "The repository's own checks",
            (p: NonNullable<typeof second>) => (p.checks?.length ? `${p.checks.join(", ")}: nothing new` : "Did not run"),
          ] as const,
        ]
      : []),
  ] as const;
  return (
    <Table label="Results on both machines" className="text-base">
      <TableHeader>
        <TableRow>
          <TableHead className="pl-0">Check</TableHead>
          <TableHead>First machine</TableHead>
          <TableHead>Second machine</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map(([label, value]) => (
          <TableRow key={label}>
            <TableHead scope="row" className="h-auto py-3 pl-0 font-normal whitespace-normal">
              {label}
            </TableHead>
            <TableCell className="whitespace-normal">{record.proof ? value(record.proof) : "No result"}</TableCell>
            <TableCell className="whitespace-normal">{second ? value(second) : "No result"}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function LoadingRun() {
  return (
    <div role="status" className="space-y-6">
      <span className="sr-only">Loading the run</span>
      <Skeleton className="h-5 w-64" />
      <Skeleton className="h-10 w-full max-w-xl" />
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-64 w-full" />
    </div>
  );
}
