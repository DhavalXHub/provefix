import type { Meta, StoryObj } from "@storybook/react-vite";

import { Results } from "@/components/results";
import type { BenchmarkCase, BenchmarkSet, Method, Share } from "@/data/benchmark";

const share = (part: number, of: number, low: number, high: number): Share => ({ count: part, of, low, high });

/** Invented numbers. They exist only to look at the layout and are never on the public site. */
const effort = { median_requests: 6, median_input_tokens: 5200, median_output_tokens: 1480, median_minutes: 7.9 };
const none = share(0, 3, 0, 0.56);
const methods: Method[] = [
  { id: "provefix", name: "Provefix", wrong: share(0, 1, 0, 0.79), fixed: share(1, 3, 0.06, 0.79), stopped: 2, reproduced: 2, harmed: 0, right_stops: none, ...effort },
  { id: "no_proof", name: "Provefix without the proof rule", wrong: share(2, 3, 0.21, 0.94), fixed: share(1, 3, 0.06, 0.79), stopped: 0, reproduced: 2, harmed: 0, right_stops: none, ...effort },
  { id: "mini_swe_agent", name: "mini-swe-agent", wrong: share(0, 0, 0, 1), fixed: none, stopped: 3, reproduced: 0, harmed: 0, right_stops: none, ...effort },
  { id: "prompt", name: "One plain prompt", wrong: share(1, 1, 0.21, 1), fixed: none, stopped: 2, reproduced: 0, harmed: 0, right_stops: none, ...effort },
];
const cases: BenchmarkCase[] = ["first", "second", "third"].map((id, place) => ({
  id,
  group: "main",
  repository: `example/${id}-repository-with-a-long-name`,
  issue: "https://github.com/me/shop/issues/1",
  fix: "https://github.com/me/shop/pull/2",
  results: {
    provefix: place === 0 ? { outcome: "fixed", reason: "", reproduced: true } : { outcome: "stopped", reason: "could_not_reproduce", reproduced: false },
    no_proof: { outcome: place === 0 ? "fixed" : "wrong", reason: "", reproduced: false },
    prompt: { outcome: place === 1 ? "wrong" : "stopped", reason: "", reproduced: false },
  },
}));
const sample = (set: BenchmarkSet["set"]): BenchmarkSet => ({
  set,
  date: "2026-01-01",
  models: { writer: "sample-writer", checker: "sample-checker" },
  runs: ["https://github.com/me/shop/actions/runs/1"],
  methods: set === "stops" || set === "attacks" ? methods.slice(0, 1) : methods,
  cases,
});

const meta = { title: "Results with invented numbers", component: Results } satisfies Meta<typeof Results>;
export default meta;
type Story = StoryObj<typeof meta>;

export const AllSets: Story = {
  args: { sets: { main: sample("main"), javascript: sample("javascript"), tuning: sample("tuning"), stops: sample("stops"), attacks: sample("attacks") } },
};
export const OnlyTheTuningSet: Story = { args: { sets: { tuning: sample("tuning") } } };
export const NotRunYet: Story = { args: { sets: {} } };
