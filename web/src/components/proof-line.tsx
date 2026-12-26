import { Check, Minus, Octagon, PencilLine, X } from "lucide-react";

import type { Station } from "@/lib/words";
import { cn } from "@/lib/utils";

const LOOK = {
  failed: { icon: X, mark: "border-failed bg-failed-soft text-failed", text: "text-failed" },
  changed: { icon: PencilLine, mark: "border-rule bg-sheet text-foreground", text: "text-foreground" },
  passed: { icon: Check, mark: "border-passed bg-passed-soft text-passed", text: "text-passed" },
  stopped: { icon: Octagon, mark: "border-rule bg-foreground text-background", text: "text-foreground" },
  "not-reached": { icon: Minus, mark: "border-border bg-background text-muted-foreground", text: "text-muted-foreground" },
};

/** The four checks in one line. The line is solid as far as the proof got. */
export function ProofLine({ stations }: { stations: Station[] }) {
  return (
    <ol className="grid md:grid-cols-4" aria-label="The proof, step by step">
      {stations.map((station, index) => {
        const { icon: Icon, mark, text } = LOOK[station.state];
        const next = stations[index + 1];
        const reached = next && next.state !== "not-reached";
        return (
          <li key={station.label} className="relative flex gap-4 pb-6 last:pb-0 md:block md:pr-6 md:pb-0 md:last:pr-0">
            {next && (
              <span
                aria-hidden
                className={cn(
                  "absolute top-10 bottom-0 left-5 border-l-2 md:top-5 md:right-0 md:bottom-auto md:left-10 md:border-t-2 md:border-l-0",
                  reached ? "border-rule" : "border-dashed border-border",
                )}
              />
            )}
            <span className={cn("relative grid size-10 shrink-0 place-items-center rounded-full border-2", mark)}>
              <Icon aria-hidden className="size-5" strokeWidth={2.5} />
            </span>
            <span className="block md:mt-3">
              <span className="block font-semibold">{station.label}</span>
              <span className={cn("block text-sm", text)}>{station.result}</span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}
