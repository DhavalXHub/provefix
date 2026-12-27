import type { Share } from "@/data/benchmark";
import type { PublicRun, RunRecord, StopReason } from "@/data/types";

export const STOP_WORDS: Record<StopReason, string> = {
  unclear_report: "The issue did not say what is wrong",
  not_a_bug: "This is not a bug",
  unsupported_project: "This kind of project is not supported",
  setup_failed: "The project could not be installed or tested",
  could_not_reproduce: "The bug could not be reproduced",
  no_valid_fix: "No fix could be proven",
  broke_other_tests: "A fix broke other tests",
  protected_files: "The fix would change a protected file",
  budget_used: "A limit was reached before there was proof",
  unsafe_request: "The issue asked for something that is not allowed",
  run_failed: "Something in Provefix itself broke",
};

export function stopWords(reason: StopReason | null): string {
  return (reason && STOP_WORDS[reason]) || "The run ended without a result";
}

export function duration(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)} s`;
  const minutes = Math.round(seconds / 60);
  return `${minutes} min`;
}

export function day(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).format(date);
}

export function count(amount: number, one: string, many = `${one}s`): string {
  return `${amount.toLocaleString("en-GB")} ${amount === 1 ? one : many}`;
}

/** Says how many of the opened pull requests were wrong. */
export function wrongWords({ count: wrong, of }: Share): string {
  if (of === 0) return "";
  if (of === 1) return wrong ? "It was wrong." : "It was not wrong.";
  return wrong ? `${wrong} of them ${wrong === 1 ? "was" : "were"} wrong.` : "None was wrong.";
}

/** A share in words, with the range that is 95% likely to hold the true share. */
export function shareWords({ count: part, of, low, high }: Share): string {
  const percent = (value: number) => `${Math.round(value * 100)}%`;
  return of === 0 ? "none opened" : `${part} of ${of}, range ${percent(low)} to ${percent(high)}`;
}

/** Only GitHub pages are linked, so that a run record cannot send a visitor anywhere else. */
export function githubLink(url: string): string | undefined {
  return /^https:\/\/github\.com\/[\w./#-]+$/.test(url) ? url : undefined;
}

export type Station = {
  label: string;
  result: string;
  state: "failed" | "changed" | "passed" | "stopped" | "not-reached";
};

/** The four checks of a run, as far as it got. */
export function stations({ record, second }: PublicRun): Station[] {
  // A step can happen twice, for example when the second model found a mistake. The last time counts.
  const done = (name: string) => record.steps.findLast((step) => step.name === name)?.ok ?? false;
  const reproduced = done("Write a test that fails");
  const labels = ["The new test fails", "The change", "The same test passes", "Everything else still passes"];
  if (record.status === "proven" && record.proof) {
    const { before, after, still_passing, passed_before } = record.proof;
    const files = record.patch.split("\n").filter((line) => line.startsWith("diff --git")).length - 1;
    const results = [
      `Failed ${before.length} of ${before.length} times`,
      `${count(files, "file")} changed`,
      `Passed ${after.length} of ${after.length} times`,
      `${still_passing} of ${passed_before} tests${second ? ", on two machines" : ""}`,
    ];
    const states = ["failed", "changed", "passed", "passed"] as const;
    return labels.map((label, i) => ({ label, result: results[i] ?? "", state: states[i] ?? "passed" }));
  }
  const stoppedAt = reproduced ? (done("Fix the cause") ? 3 : 1) : 0;
  return labels.map((label, i) => {
    if (i < stoppedAt) {
      return { label, result: i === 0 ? "Failed, as the issue says" : "Done", state: i === 0 ? "failed" : "changed" };
    }
    return i === stoppedAt
      ? { label, result: "Stopped before this", state: "stopped" }
      : { label, result: "Not reached", state: "not-reached" };
  });
}

/** One sentence that answers the visitor's first question. */
export function verdict({ record, second }: PublicRun): string {
  if (record.status !== "proven" || !record.proof) {
    return `${stopWords(record.stop_reason)}, so no pull request was opened.`;
  }
  const { before, after, still_passing, passed_before } = record.proof;
  const machines = second
    ? ` A second machine repeated all of it: ${second.still_passing} of ${second.passed_before} older tests pass there too.`
    : "";
  return (
    `The new test failed ${before.length} of ${before.length} times on the original code and passed ` +
    `${after.length} of ${after.length} times with the change. ` +
    `${still_passing} of ${passed_before} older tests still pass.${machines}`
  );
}

export function firstError(record: RunRecord): string {
  const failed = record.proof?.before[0]?.cases.find((test) => test.outcome === "failed");
  return failed?.message ?? "";
}
