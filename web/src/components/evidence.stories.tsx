import type { Meta, StoryObj } from "@storybook/react-vite";

import { Diff } from "@/components/diff";
import { Output } from "@/components/output";
import { ProofLine } from "@/components/proof-line";
import { RunSteps } from "@/components/run-steps";
import { Status } from "@/components/status";
import type { PublicRun } from "@/data/types";
import { parseDiff } from "@/lib/diff";
import { stations } from "@/lib/words";

import proven from "../../tests/fixtures/runs/shop-1-1.json";
import stopped from "../../tests/fixtures/runs/shop-2-1.json";

/** Made by the real pipeline with hand-written answers. These runs are for tests and never on the public site. */
const RUNS = { proven: proven as unknown as PublicRun, stopped: stopped as unknown as PublicRun };

const meta = { title: "Evidence" } satisfies Meta;
export default meta;
type Story = StoryObj<typeof meta>;

export const ProofOfAFix: Story = { render: () => <ProofLine stations={stations(RUNS.proven)} /> };
export const ProofThatStopped: Story = { render: () => <ProofLine stations={stations(RUNS.stopped)} /> };

export const StatusWords: Story = {
  render: () => (
    <p className="flex gap-6">
      <Status proven />
      <Status proven={false} />
    </p>
  ),
};

export const Patch: Story = {
  render: () => (
    <div className="space-y-6">
      {parseDiff(RUNS.proven.record.patch).map((file) => (
        <Diff key={file.path} file={file} />
      ))}
    </div>
  ),
};

export const TestOutput: Story = {
  render: () => (
    <Output label="Output of the failing test" text={RUNS.proven.record.proof?.before[0]?.command.output ?? ""} />
  ),
};

export const LongOutput: Story = {
  render: () => (
    <Output
      label="A very long line"
      text={Array.from({ length: 60 }, (_, line) => `${line} ${"long ".repeat(60)}`).join("\n")}
    />
  ),
};

export const Steps: Story = { render: () => <RunSteps steps={RUNS.proven.record.steps} /> };
export const StepsOfAStoppedRun: Story = { render: () => <RunSteps steps={RUNS.stopped.record.steps} /> };
