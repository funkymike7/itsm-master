import type { ProblemDoc } from "@/lib/problem";
import { problemMessage } from "@/lib/problem";

export function ProblemAlert({
  problem,
  fallback,
}: {
  problem: ProblemDoc | string;
  fallback?: string;
}) {
  const text =
    typeof problem === "string" ? problem : problemMessage(problem, fallback ?? "Request failed");
  return (
    <div
      role="alert"
      className="rounded-md border border-destructive/40 bg-card px-4 py-3 text-sm text-destructive"
    >
      {text}
    </div>
  );
}
