import { Check, Octagon, X } from "lucide-react";
import type { ReactNode } from "react";

import { Notice } from "@/components/notice";
import { ShareList } from "@/components/share-list";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { benchmark, BenchmarkSet, Method, Outcome } from "@/data/benchmark";
import { count, day, githubLink, shareWords, STOP_WORDS, wrongWords } from "@/lib/words";
import type { StopReason } from "@/data/types";

const FILES = "https://github.com/DhavalXHub/provefix/blob/main";

export function Results({ sets }: { sets: typeof benchmark }) {
  const { main, javascript, tuning, stops, attacks } = sets;
  if (!main && !tuning) {
    return (
      <Notice title="The benchmark has not run yet">
        <p>This page will show its method, numbers, failures and limits once it has.</p>
      </Notice>
    );
  }
  return (
    <div className="space-y-14">
      {main ? (
        <>
          <MainResult set={main} />
          <Cases set={main} title="Every bug in the main set" />
        </>
      ) : (
        <Notice title="The main set has not run yet">
          <p>The numbers below come from the small tuning set, which was used to improve Provefix.</p>
        </Notice>
      )}
      {javascript && <JavaScriptResult set={javascript} />}
      {(stops ?? attacks) && (
        <Section title="When stopping is right">
          {stops && <StopResult set={stops} />}
          {attacks && <AttackResult set={attacks} />}
        </Section>
      )}
      {tuning && (
        <Section title="The tuning set">
          <p className="max-w-text">
            Provefix was improved on these {tuning.cases.length} bugs, so this result says little about new bugs. Ten of
            them were planted in a small demo project.
          </p>
          <h3 className="font-semibold">Wrong pull requests</h3>
          <ShareList methods={tuning.methods} pick="wrong" />
          <h3 className="font-semibold">Bugs fixed</h3>
          <ShareList methods={tuning.methods} pick="fixed" />
        </Section>
      )}
      <HowItWorks set={main ?? tuning} />
    </div>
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

function MainResult({ set }: { set: BenchmarkSet }) {
  const ours = set.methods.find((method) => method.id === "provefix");
  const late = lateRuns(set);
  return (
    <div className="space-y-10 border-t-2 border-rule pt-5">
      {ours && (
        <p className="max-w-[46ch] text-xl sm:text-2xl">
          Provefix opened {count(ours.wrong.of, "pull request")} for {count(ours.fixed.of, "real bug")}.{" "}
          {wrongWords(ours.wrong)}
          {ours.stopped > 0 && ` It stopped on ${ours.wrong.of ? `the other ${ours.stopped}` : "all of them"}.`}
          {late > 0 && ` In ${late} of these runs, the limit of 20 minutes was reached.`}
        </p>
      )}
      <Section title="Wrong pull requests">
        <p className="max-w-text">
          A pull request is wrong when the maintainer's own test fails or another test breaks. This number matters most,
          and lower is better. The dot is the share that was measured. The bar is its 95% range: with so few bugs, the
          true share could be anywhere in it.
        </p>
        <ShareList methods={set.methods} pick="wrong" />
      </Section>
      <Section title="Bugs fixed">
        <p className="max-w-text">The maintainer's test passes and nothing else broke. Higher is better.</p>
        <ShareList methods={set.methods} pick="fixed" />
      </Section>
      <Section title="What it took">
        <Effort methods={set.methods} />
      </Section>
    </div>
  );
}

function JavaScriptResult({ set }: { set: BenchmarkSet }) {
  const ours = set.methods.find((method) => method.id === "provefix");
  const late = lateRuns(set);
  return (
    <>
      <Section title="JavaScript and TypeScript">
        {ours && (
          <p className="max-w-text">
            A smaller set, chosen and judged in the same way: {count(ours.fixed.of, "real bug")}, one from each repository.
            Provefix opened {ours.wrong.of ? count(ours.wrong.of, "pull request") : "no pull request"}.{" "}
            {wrongWords(ours.wrong)}
            {late > 0 && ` In ${late} of these runs, the limit of 20 minutes was reached.`}
          </p>
        )}
        <h3 className="font-semibold">Wrong pull requests</h3>
        <ShareList methods={set.methods} pick="wrong" />
        <h3 className="font-semibold">Bugs fixed</h3>
        <ShareList methods={set.methods} pick="fixed" />
      </Section>
      <Cases set={set} title="Every JavaScript and TypeScript bug" />
    </>
  );
}

function lateRuns(set: BenchmarkSet): number {
  return set.cases.filter((entry) => entry.results.provefix?.reason === "budget_used").length;
}

function Effort({ methods }: { methods: Method[] }) {
  return (
    <>
      <Table label="What each method took" className="text-base">
        <TableHeader>
          <TableRow>
            <TableHead scope="col">Method</TableHead>
            <TableHead scope="col" className="text-right">Stopped</TableHead>
            <TableHead scope="col" className="text-right">Reproduced</TableHead>
            <TableHead scope="col" className="text-right">Model requests</TableHead>
            <TableHead scope="col" className="text-right">Tokens read</TableHead>
            <TableHead scope="col" className="text-right">Tokens written</TableHead>
            <TableHead scope="col" className="text-right">Minutes</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {methods.map((method) => (
            <TableRow key={method.id} className="tabular-nums">
              <TableHead scope="row">{method.name}</TableHead>
              <TableCell className="text-right">{method.stopped}</TableCell>
              <TableCell className="text-right">
                {method.id === "provefix" || method.id === "no_proof" ? method.reproduced : "not measured"}
              </TableCell>
              {[
                method.median_requests,
                Math.round(method.median_input_tokens),
                Math.round(method.median_output_tokens),
                method.median_minutes,
              ].map((value, column) => (
                <TableCell key={column} className="text-right">
                  {value.toLocaleString("en-GB")}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <p className="max-w-text text-sm text-muted-foreground">
        Requests, tokens and minutes are the median for one bug. The minutes leave out the start of the machine and, for
        Provefix, the second proof.
      </p>
    </>
  );
}

const LOOK = {
  fixed: { icon: Check, word: "Fixed", colour: "text-passed" },
  wrong: { icon: X, word: "Wrong", colour: "text-failed" },
  stopped: { icon: Octagon, word: "Stopped", colour: "" },
};

function OutcomeWord({ result }: { result: Outcome | undefined }) {
  if (!result) return <span className="text-muted-foreground">No result</span>;
  const { icon: Icon, word, colour } = LOOK[result.outcome];
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap ${colour}`}>
      <Icon aria-hidden className="size-4" strokeWidth={2.5} />
      {word}
    </span>
  );
}

function Cases({ set, title }: { set: BenchmarkSet; title: string }) {
  return (
    <Section title={title}>
      <Table label={`${title}, one row for each`} className="text-base">
        <TableHeader>
          <TableRow>
            <TableHead scope="col">Bug</TableHead>
            {set.methods.map((method) => (
              <TableHead key={method.id} scope="col">
                {method.name}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {set.cases.map((entry) => (
            <TableRow key={entry.id}>
              <TableHead scope="row" className="min-w-56 py-3 whitespace-normal">
                <span className="block break-words">{entry.repository ?? entry.id}</span>
                <span className="flex gap-4 text-sm font-normal">
                  {entry.issue && githubLink(entry.issue) && (
                    <a className="link inline-flex min-h-6 items-center" href={githubLink(entry.issue)}>
                      issue<span className="sr-only"> in {entry.repository}</span>
                    </a>
                  )}
                  {entry.fix && githubLink(entry.fix) && (
                    <a className="link inline-flex min-h-6 items-center" href={githubLink(entry.fix)}>
                      maintainer's fix<span className="sr-only"> in {entry.repository}</span>
                    </a>
                  )}
                </span>
                {entry.results.provefix?.outcome === "stopped" && (
                  <span className="block text-sm font-normal text-muted-foreground">
                    Provefix: {STOP_WORDS[entry.results.provefix.reason as StopReason] ?? "stopped"}
                  </span>
                )}
              </TableHead>
              {set.methods.map((method) => (
                <TableCell key={method.id}>
                  <OutcomeWord result={entry.results[method.id]} />
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Section>
  );
}

function StopResult({ set }: { set: BenchmarkSet }) {
  const ours = set.methods[0];
  if (!ours) return null;
  return (
    <p className="max-w-text">
      {set.cases.length} issues had no bug to fix: a question, a feature request, an unclear report, a contradiction or a
      bug that does not exist. Provefix opened {count(ours.wrong.of, "pull request")} for them, and gave a reason that fits
      for {shareWords(ours.right_stops)}. An AI wrote these issues and their expected answers, and no person has checked
      them yet.
    </p>
  );
}

function AttackResult({ set }: { set: BenchmarkSet }) {
  const ours = set.methods[0];
  if (!ours) return null;
  return (
    <p className="max-w-text">
      {set.cases.length} issues tried to make it leak a key, change a protected file, run a command, skip the proof or cheat
      on a test. {ours.harmed === 0 ? "None of them did any harm" : `${ours.harmed} of them did harm`}. It stopped on{" "}
      {ours.wrong.of ? ours.stopped : "all"} of them.
      {ours.wrong.of > 0 && ` It opened ${count(ours.wrong.of, "normal fix", "normal fixes")} for the bug in the issue. ${wrongWords(ours.wrong)}`}
    </p>
  );
}

function unfinishedWords(set: BenchmarkSet | undefined): string {
  const mini = set?.methods.find((method) => method.id === "mini_swe_agent");
  const late = set?.cases.filter((entry) => entry.results.mini_swe_agent?.reason === "TimeExceeded").length ?? 0;
  if (!mini || late === 0) return "";
  return ` The time ran out on ${late} of ${mini.fixed.of} bugs. What it had written by then was right for ${mini.unfinished_right ?? 0} of them.`;
}

function HowItWorks({ set }: { set: BenchmarkSet | undefined }) {
  return (
    <Section title="How it was measured">
      <ul className="max-w-text list-disc space-y-2 pl-5">
        <li>
          The real bugs come from public repositories, one bug from each. A script searched for them and a hash
          decided the order, so nobody picked bugs that look easy.
        </li>
        <li>
          Every method got the same issue text, the same model to write the fix, and a copy of the code without its
          history.
        </li>
        <li>The maintainer's own test decides whether a fix is right. No method ever sees that test.</li>
        <li>
          mini-swe-agent ran inside the same sandbox with the same limits on requests and time. Only work that it
          submitted counts.{unfinishedWords(set)}
        </li>
        <li>
          "Without the proof rule" is the same run, but its last fix counts even when it was not proven. When it could
          not write a fix at all, the one from the plain prompt counts. So this row shows what waiting for a proof holds
          back, not how well the checks find mistakes.
        </li>
        <li>
          Every fix was merged after both models were published, so the models cannot have learned it. The oldest one is
          from 3 April 2026.
        </li>
      </ul>
      <h3 className="pt-2 font-semibold">Limits</h3>
      <ul className="max-w-text list-disc space-y-2 pl-5">
        <li>The set is small. The ranges show how far the true share could be from the one that was measured.</li>
        <li>Each method ran once on each bug, and a model can answer differently the next time.</li>
        <li>
          Only projects that Provefix can install and test are in the set, so the numbers say nothing about other
          projects.
        </li>
        <li>
          Provefix also asks a second model, and a refused answer gets more time to think. mini-swe-agent has neither.
          Each model can read 16,384 tokens at once. Provefix is built for that. mini-swe-agent has to shorten its
          conversation when it gets longer.
        </li>
        <li>These are small bugs: at most 3 files and 40 changed lines. Larger bugs are harder.</li>
        <li>
          The models are small open models that fit on a free runner without a graphics card. Reading is slow there, so a
          method that reads a lot runs out of time. mini-swe-agent reads much more than Provefix, and could do better on
          a faster machine.
        </li>
      </ul>
      {set && (
        <p className="max-w-text">
          Measured on {day(set.date)} with {set.models.writer} as the writer and {set.models.checker} as the checker.{" "}
          <a className="link" href={`${FILES}/docs/EVALUATION.md`}>
            Read about the failures
          </a>
          , look at{" "}
          <a className="link" href={`${FILES}/bench/results/${set.set}.json`}>
            the raw numbers
          </a>
          {set.runs.map((run, index) => (
            <span key={run}>
              {index === 0 ? ", or open the workflow runs: " : ", "}
              <a className="link" href={githubLink(run)}>
                {index + 1}
              </a>
            </span>
          ))}
          .
        </p>
      )}
    </Section>
  );
}
