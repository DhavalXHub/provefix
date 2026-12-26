import { useSyncExternalStore } from "react";

export type Route =
  | { page: "runs" }
  | { page: "run"; id: string }
  | { page: "results" }
  | { page: "set-up" }
  | { page: "not-found" };

export function parseRoute(hash: string): Route {
  const path = hash.replace(/^#\/?/, "").replace(/\/$/, "");
  if (path === "" || path === "runs") return { page: "runs" };
  if (path === "results") return { page: "results" };
  if (path === "set-up") return { page: "set-up" };
  const run = /^runs\/([^/]+)$/.exec(path);
  return run?.[1] ? { page: "run", id: decode(run[1]) } : { page: "not-found" };
}

function decode(text: string): string {
  try {
    return decodeURIComponent(text);
  } catch {
    return "";
  }
}

function subscribe(changed: () => void) {
  window.addEventListener("hashchange", changed);
  return () => window.removeEventListener("hashchange", changed);
}

export function useHash(): string {
  return useSyncExternalStore(subscribe, () => window.location.hash);
}
