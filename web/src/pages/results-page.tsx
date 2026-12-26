import { Notice } from "@/components/notice";

export function ResultsPage() {
  return (
    <div className="space-y-8">
      <h1 className="text-2xl sm:text-3xl">Benchmark results</h1>
      <Notice title="The benchmark has not run yet">
        <p>This page will show its method, numbers, failures and limits once it has.</p>
      </Notice>
    </div>
  );
}
