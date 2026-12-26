import { useCallback, useEffect, useState } from "react";

import type { PublicRun, RunSummary } from "@/data/types";

/** The branch that the publish job writes to. A Provefix Worker serves the same paths. */
const DATA_URL =
  import.meta.env.VITE_DATA_URL ??
  "https://raw.githubusercontent.com/DhavalXHub/provefix-playground/provefix-runs";

const RUN_ID = /^[A-Za-z0-9._-]+$/;

export class DataError extends Error {
  readonly kind: "missing" | "busy" | "down";

  constructor(kind: "missing" | "busy" | "down") {
    super(kind);
    this.kind = kind;
  }
}

export type Loaded<T> =
  | { state: "loading" }
  | { state: "ready"; data: T }
  | { state: "failed"; kind: DataError["kind"]; retry: () => void };

async function get(path: string, signal: AbortSignal): Promise<unknown> {
  let answer: Response;
  try {
    answer = await fetch(`${DATA_URL}/${path}`, { signal });
  } catch (error) {
    if (signal.aborted) throw error;
    throw new DataError("down");
  }
  if (answer.status === 404) throw new DataError("missing");
  if (answer.status === 403 || answer.status === 429) throw new DataError("busy");
  if (!answer.ok) throw new DataError("down");
  try {
    return await answer.json();
  } catch {
    throw new DataError("down");
  }
}

export async function loadRuns(signal: AbortSignal): Promise<RunSummary[]> {
  try {
    const runs = await get("index.json", signal);
    if (!Array.isArray(runs)) throw new DataError("down");
    return runs as RunSummary[];
  } catch (error) {
    if (error instanceof DataError && error.kind === "missing") return [];
    throw error;
  }
}

export async function loadRun(id: string, signal: AbortSignal): Promise<PublicRun> {
  if (!RUN_ID.test(id)) throw new DataError("missing");
  const run = (await get(`runs/${id}.json`, signal)) as PublicRun | null;
  if (run?.record?.version !== 1) throw new DataError("down");
  return run;
}

/** Load something, and load it again when the visitor asks for it. `load` must keep its identity between renders. */
export function useLoaded<T>(load: (signal: AbortSignal) => Promise<T>): Loaded<T> {
  const [result, setResult] = useState<{ load: unknown; loaded: Loaded<T> }>({ load, loaded: { state: "loading" } });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => {
    setResult({ load, loaded: { state: "loading" } });
    setAttempt((count) => count + 1);
  }, [load]);

  useEffect(() => {
    const abort = new AbortController();
    load(abort.signal).then(
      (data) => setResult({ load, loaded: { state: "ready", data } }),
      (error: unknown) => {
        if (abort.signal.aborted) return;
        const kind = error instanceof DataError ? error.kind : "down";
        setResult({ load, loaded: { state: "failed", kind, retry } });
      },
    );
    return () => abort.abort();
  }, [load, attempt, retry]);

  return result.load === load ? result.loaded : { state: "loading" };
}
