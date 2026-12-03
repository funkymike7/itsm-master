/** RFC 9457 problem+json as returned by the lab API. */

export type ProblemDoc = {
  type?: string;
  title?: string;
  status?: number;
  detail?: string;
  code?: string;
};

export function isProblemDoc(value: unknown): value is ProblemDoc {
  return Boolean(value && typeof value === "object");
}

export function problemMessage(problem: ProblemDoc, fallback = "Request failed"): string {
  return problem.detail || problem.title || fallback;
}
