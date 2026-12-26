import { useEffect, useRef } from "react";

import { Notice } from "@/components/notice";
import { type Route, parseRoute, useHash } from "@/lib/route";
import { cn } from "@/lib/utils";
import { ResultsPage } from "@/pages/results-page";
import { RunPage } from "@/pages/run-page";
import { RunsPage } from "@/pages/runs-page";
import { SetUpPage } from "@/pages/set-up-page";

const LINKS = [
  { href: "#/", label: "Runs", pages: ["runs", "run"] },
  { href: "#/results", label: "Results", pages: ["results"] },
  { href: "#/set-up", label: "Set up", pages: ["set-up"] },
];

const TITLES: Record<Route["page"], string> = {
  runs: "Provefix: bug fixes with proof",
  run: "Run - Provefix",
  results: "Benchmark results - Provefix",
  "set-up": "Set up - Provefix",
  "not-found": "Page not found - Provefix",
};

export function App() {
  const hash = useHash();
  const route = parseRoute(hash);
  const main = useRef<HTMLElement>(null);
  const first = useRef(true);

  useEffect(() => {
    document.title = TITLES[route.page];
    if (first.current) {
      first.current = false;
      return;
    }
    window.scrollTo(0, 0);
    main.current?.focus();
  }, [hash, route.page]);

  return (
    <div className="mx-auto flex min-h-dvh max-w-5xl flex-col px-4 sm:px-8">
      <a
        href="#main"
        onClick={(event) => {
          event.preventDefault();
          main.current?.focus();
        }}
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:bg-sheet focus:p-3"
      >
        Skip to the content
      </a>
      <header className="flex flex-wrap items-center justify-between gap-x-8 border-b border-border py-3">
        <a href="#/" className="inline-flex min-h-11 items-center gap-2.5 text-lg font-semibold">
          <svg aria-hidden viewBox="0 0 24 24" className="size-6" fill="none" stroke="currentColor" strokeWidth="2.5">
            <path d="M3 3h18v18H3z" />
            <path d="m7.5 12.5 3 3 6-7" />
          </svg>
          Provefix
        </a>
        <nav aria-label="Main">
          <ul className="-mx-3 flex">
            {LINKS.map(({ href, label, pages }) => {
              const current = pages.includes(route.page);
              return (
                <li key={href}>
                  <a
                    href={href}
                    aria-current={current ? "page" : undefined}
                    className={cn(
                      "inline-flex min-h-11 items-center px-3 underline-offset-8 hover:underline",
                      current && "font-semibold underline decoration-2",
                    )}
                  >
                    {label}
                  </a>
                </li>
              );
            })}
          </ul>
        </nav>
      </header>
      <main id="main" ref={main} tabIndex={-1} className="flex-1 py-10 outline-none sm:py-14">
        <Page route={route} />
      </main>
      <footer className="flex flex-wrap gap-x-8 gap-y-1 border-t border-border py-6 text-sm text-muted-foreground">
        <a className="link inline-flex min-h-11 items-center" href="https://github.com/DhavalXHub/provefix">
          Source code
        </a>
        <a className="link inline-flex min-h-11 items-center" href="https://github.com/DhavalXHub/provefix-playground">
          Playground with planted bugs
        </a>
      </footer>
    </div>
  );
}

function Page({ route }: { route: Route }) {
  switch (route.page) {
    case "runs":
      return <RunsPage />;
    case "run":
      return <RunPage key={route.id} id={route.id} />;
    case "results":
      return <ResultsPage />;
    case "set-up":
      return <SetUpPage />;
    case "not-found":
      return (
        <Notice title="This page does not exist">
          <p>
            The address may be old or mistyped.{" "}
            <a className="link" href="#/">
              Go to the runs
            </a>
          </p>
        </Notice>
      );
  }
}
