/** Client copy of the change state machine for the transition control. */

export const CHANGE_TYPES = ["standard", "normal", "emergency"] as const;
export const CHANGE_RISK = ["low", "medium", "high", "critical"] as const;
export const CHANGE_IMPACT = ["low", "medium", "high", "critical"] as const;
export const CHANGE_URGENCY = ["low", "medium", "high", "critical"] as const;

export const CHANGE_STATES = [
  "draft",
  "assessed",
  "awaiting_approval",
  "authorized",
  "scheduled",
  "implementing",
  "validating",
  "completed",
  "failed",
  "cancelled",
  "reviewed",
] as const;

export const CHANGE_TRANSITIONS: Record<string, readonly string[]> = {
  draft: ["assessed", "cancelled"],
  assessed: ["awaiting_approval", "authorized", "cancelled"],
  awaiting_approval: ["authorized", "cancelled"],
  authorized: ["scheduled", "cancelled"],
  scheduled: ["implementing", "cancelled"],
  implementing: ["validating", "failed", "cancelled"],
  validating: ["completed", "failed"],
  completed: ["reviewed"],
  failed: ["reviewed"],
  cancelled: [],
  reviewed: [],
};

const REASON_REQUIRED = new Set(["cancelled", "failed"]);

export function nextChangeStates(
  current: string,
  opts: { changeType: string; changeModel?: string | null },
): readonly string[] {
  const options = CHANGE_TRANSITIONS[current] ?? [];
  if (current !== "assessed") {
    return options;
  }
  const canPreauthorize =
    opts.changeType === "standard" && Boolean(opts.changeModel && opts.changeModel.trim());
  if (canPreauthorize) {
    return options;
  }
  return options.filter((target) => target !== "authorized");
}

export function changeTransitionNeedsReason(target: string): boolean {
  return REASON_REQUIRED.has(target);
}

export function changeTransitionNeedsReview(target: string): boolean {
  return target === "reviewed";
}

export function standardRequiresModel(changeType: string): boolean {
  return changeType === "standard";
}
