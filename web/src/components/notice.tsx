import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import type { DataError } from "@/data/api";

const PROBLEMS = {
  busy: {
    title: "GitHub is limiting requests",
    text: "The run records are stored on GitHub, and it has refused more requests from your network for now. Wait a few minutes and try again.",
  },
  down: {
    title: "The run records did not load",
    text: "GitHub, where they are stored, did not answer. Check your connection and try again.",
  },
};

/** With `alone`, the notice is all that the page shows, so its title is the heading of the page. */
export function Notice({ title, alone = false, children }: { title: string; alone?: boolean; children: ReactNode }) {
  const Heading = alone ? "h1" : "h2";
  return (
    <section className="border-t-2 border-rule py-6">
      <Heading className="text-xl">{title}</Heading>
      <div className="mt-2 max-w-text space-y-4 text-muted-foreground">{children}</div>
    </section>
  );
}

type LoadProblemProps = { kind: Exclude<DataError["kind"], "missing">; alone?: boolean; retry: () => void };

export function LoadProblem({ kind, alone, retry }: LoadProblemProps) {
  const problem = PROBLEMS[kind];
  return (
    <div role="alert">
      <Notice title={problem.title} alone={alone}>
        <p>{problem.text}</p>
        <Button onClick={retry} className="h-11 px-5 text-base">
          Try again
        </Button>
      </Notice>
    </div>
  );
}
