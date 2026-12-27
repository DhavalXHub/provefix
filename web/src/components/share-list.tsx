import type { Method, Share } from "@/data/benchmark";
import { cn } from "@/lib/utils";
import { shareWords } from "@/lib/words";

/** One row for each method: a dot for the share, a bar for its 95% range, and the same in words. */
export function ShareList({ methods, pick }: { methods: Method[]; pick: "wrong" | "fixed" }) {
  return (
    <div>
      <ul className="divide-y divide-border border-y border-border">
        {methods.map((method) => {
          const share = method[pick];
          return (
            <li key={method.id} className="grid gap-x-6 gap-y-2 py-3 sm:grid-cols-[15rem_1fr_14.5rem] sm:items-center">
              <span className={cn(method.id === "provefix" && "font-semibold")}>{method.name}</span>
              <span className="tabular-nums sm:order-last">{shareWords(share)}</span>
              <Plot share={share} />
            </li>
          );
        })}
      </ul>
      <div aria-hidden className="grid gap-x-6 pt-1 text-sm text-muted-foreground sm:grid-cols-[15rem_1fr_14.5rem]">
        <span className="flex justify-between tabular-nums sm:col-start-2">
          <span>0%</span>
          <span>50%</span>
          <span>100%</span>
        </span>
      </div>
    </div>
  );
}

function Plot({ share: { count, of, low, high } }: { share: Share }) {
  return (
    <span aria-hidden className="relative block h-5">
      <span className="absolute inset-x-0 top-1/2 border-t border-border" />
      {[0, 50, 100].map((at) => (
        <span key={at} className="absolute inset-y-0 border-l border-border" style={{ left: `${at}%` }} />
      ))}
      {of > 0 && (
        <>
          <span
            className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-primary/40"
            style={{ left: `${low * 100}%`, width: `${(high - low) * 100}%` }}
          />
          <span
            className="absolute top-1/2 size-3 -translate-1/2 rounded-full bg-primary ring-2 ring-background"
            style={{ left: `${(count / of) * 100}%` }}
          />
        </>
      )}
    </span>
  );
}
