import { Status } from "@/components/status";
import type { RunSummary } from "@/data/types";
import { count, day, duration, stopWords } from "@/lib/words";

export function RunList({ runs }: { runs: RunSummary[] }) {
  return (
    <ul className="border-b border-border">
      {runs.map((run) => {
        const proven = run.status === "proven";
        return (
          <li key={run.id} className="border-t border-border">
            <a
              href={`#/runs/${encodeURIComponent(run.id)}`}
              className="group grid gap-x-8 gap-y-1 py-4 hover:bg-accent sm:grid-cols-[7rem_1fr_auto] sm:items-baseline"
            >
              <Status proven={proven} className="sm:self-start" />
              <span className="min-w-0">
                <span className="block font-semibold break-words underline-offset-4 group-hover:underline">{run.title}</span>
                <span className="block text-sm text-muted-foreground">
                  {proven ? `${count(run.tests, "older test")} still ${run.tests === 1 ? "passes" : "pass"}` : stopWords(run.stop_reason)}
                </span>
              </span>
              <span className="text-sm text-muted-foreground">
                {day(run.started_at)}, {duration(run.seconds)}
                {run.planted && ", planted issue"}
              </span>
            </a>
          </li>
        );
      })}
    </ul>
  );
}
