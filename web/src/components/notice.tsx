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

export function Notice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t-2 border-rule py-6">
      <h2 className="text-xl">{title}</h2>
      <div className="mt-2 max-w-[70ch] space-y-4 text-muted-foreground">{children}</div>
    </section>
  );
}

export function LoadProblem({ kind, retry }: { kind: Exclude<DataError["kind"], "missing">; retry: () => void }) {
  const problem = PROBLEMS[kind];
  return (
    <div role="alert">
      <Notice title={problem.title}>
        <p>{problem.text}</p>
        <Button onClick={retry} className="h-11 px-5 text-base">
          Try again
        </Button>
      </Notice>
    </div>
  );
}
