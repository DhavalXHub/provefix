/** The files that bench/summary.py writes. The build reads them, so the site shows only results from this repository. */

export type Share = { count: number; of: number; low: number; high: number };

export type MethodId = "provefix" | "no_proof" | "mini_swe_agent" | "prompt";

export type Method = {
  id: MethodId;
  name: string;
  wrong: Share;
  fixed: Share;
  stopped: number;
  unfinished_right?: number;
  reproduced: number;
  harmed: number;
  right_stops: Share;
  median_requests: number;
  median_input_tokens: number;
  median_output_tokens: number;
  median_minutes: number;
};

export type Outcome = { outcome: "fixed" | "wrong" | "stopped"; reason: string; reproduced: boolean };

export type BenchmarkCase = {
  id: string;
  group: string;
  repository?: string;
  issue?: string;
  fix?: string;
  results: Partial<Record<MethodId, Outcome>>;
};

export type BenchmarkSet = {
  set: "main" | "javascript" | "tuning" | "stops" | "attacks";
  date: string;
  models: Record<string, string>;
  runs: string[];
  methods: Method[];
  cases: BenchmarkCase[];
};

const files = import.meta.glob<BenchmarkSet>("../../../bench/results/*.json", { eager: true, import: "default" });

export const benchmark: Partial<Record<BenchmarkSet["set"], BenchmarkSet>> = Object.fromEntries(
  Object.values(files).map((file) => [file.set, file]),
);
