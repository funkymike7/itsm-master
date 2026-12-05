/** Client copy of the problem state machine for the transition control. */

export const PROBLEM_STATES = [
  "identified",
  "assessing",
  "investigating",
  "known_error",
  "corrective_action_planned",
  "resolved",
  "closed",
] as const;

export const PROBLEM_TRANSITIONS: Record<string, readonly string[]> = {
  identified: ["assessing"],
  assessing: ["investigating", "identified"],
  investigating: ["known_error", "assessing"],
  known_error: ["corrective_action_planned", "investigating"],
  corrective_action_planned: ["resolved", "known_error"],
  resolved: ["closed", "investigating"],
  closed: ["investigating"],
};

export const PROBLEM_SOURCES = ["user", "monitoring", "clustering"] as const;

export function nextProblemStates(current: string): readonly string[] {
  return PROBLEM_TRANSITIONS[current] ?? [];
}

export function problemTransitionNeedsReason(current: string, target: string): boolean {
  return (current === "resolved" || current === "closed") && target === "investigating";
}

export function problemTransitionNeedsCause(
  target: string,
  existingCause?: string | null,
): boolean {
  return target === "known_error" && !(existingCause && existingCause.trim());
}

export function linesToList(value: string): string[] {
  return value
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
}

export function listToLines(value: unknown[] | undefined | null): string {
  if (!value || value.length === 0) {
    return "";
  }
  return value.map((item) => String(item)).join("\n");
}
