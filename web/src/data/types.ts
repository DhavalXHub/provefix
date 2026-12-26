/** The run records that the publish job writes. See agent/src/provefix/publish.py. */

export type StopReason =
  | "unclear_report"
  | "not_a_bug"
  | "unsupported_project"
  | "setup_failed"
  | "could_not_reproduce"
  | "no_valid_fix"
  | "broke_other_tests"
  | "protected_files"
  | "budget_used"
  | "unsafe_request"
  | "run_failed";

export type RunSummary = {
  id: string;
  repository: string;
  issue: number;
  title: string;
  status: "proven" | "stopped";
  stop_reason: StopReason | null;
  started_at: string;
  seconds: number;
  planted: boolean;
  tests: number;
  pull_request: string;
};

export type Command = {
  command: string;
  exit_code: number;
  seconds: number;
  output: string;
  stopped_by: "" | "time" | "output";
};

export type TestCase = {
  id: string;
  outcome: "passed" | "failed" | "error" | "skipped";
  error_type: string;
  message: string;
};

export type SuiteRun = { command: Command; cases: TestCase[] };

export type Proof = {
  test_ids: string[];
  before: SuiteRun[];
  after: SuiteRun[];
  passed_before: number;
  still_passing: number;
  checks?: string[];
  broken: string[];
  unstable: string[];
};

export type ModelCall = {
  purpose: string;
  model: string;
  prompt: string;
  answer: string;
  input_tokens: number;
  output_tokens: number;
  seconds: number;
};

export type Step = {
  name: string;
  summary: string;
  seconds: number;
  ok: boolean;
  commands: Command[];
  model_calls: ModelCall[];
};

export type RunRecord = {
  version: 1;
  id: string;
  issue: { repository: string; number: number; title: string; body: string; labels: string[]; base_sha: string };
  started_at: string;
  seconds: number;
  models: Record<string, string>;
  status: "proven" | "stopped";
  stop_reason: StopReason | null;
  stop_detail: string;
  help_wanted: string;
  problem: string;
  change: string;
  unchecked: string[];
  test_path: string;
  patch: string;
  proof: Proof | null;
  usage: { requests: number; input_tokens: number; output_tokens: number };
  steps: Step[];
};

export type PublicRun = {
  record: RunRecord;
  second: Proof | null;
  pull_request: string;
  comment: string;
  workflow_run: string;
  planted: boolean;
};
