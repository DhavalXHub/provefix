import { Results } from "@/components/results";
import { benchmark } from "@/data/benchmark";

export function ResultsPage() {
  return (
    <div className="space-y-8">
      <h1 className="text-2xl sm:text-3xl">Benchmark results</h1>
      <Results sets={benchmark} />
    </div>
  );
}
