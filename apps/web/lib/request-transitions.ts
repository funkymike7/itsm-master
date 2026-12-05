/** Client copy of the request state machine for the transition control. */

export const REQUEST_TRANSITIONS: Record<string, readonly string[]> = {
  submitted: ["awaiting_approval", "fulfilling", "cancelled"],
  awaiting_approval: ["fulfilling", "rejected"],
  fulfilling: ["fulfilled", "cancelled"],
  fulfilled: [],
  rejected: [],
  cancelled: [],
};

const REASON_REQUIRED = new Set(["cancelled", "rejected"]);

export function nextRequestStates(current: string, requiresApproval: boolean): readonly string[] {
  const options = REQUEST_TRANSITIONS[current] ?? [];
  if (current === "submitted" && requiresApproval) {
    return options.filter((target) => target !== "fulfilling");
  }
  return options;
}

export function requestTransitionNeedsReason(target: string): boolean {
  return REASON_REQUIRED.has(target);
}
