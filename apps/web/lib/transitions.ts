/** Client copy of the incident state machine for the transition control. */

export const INCIDENT_TRANSITIONS: Record<string, readonly string[]> = {
  new: ["classified", "cancelled", "pending_customer"],
  classified: ["assigned", "cancelled"],
  assigned: ["investigating", "cancelled", "pending_customer"],
  investigating: [
    "resolution_proposed",
    "cancelled",
    "pending_customer",
    "pending_vendor",
    "pending_change",
    "pending_approval",
  ],
  resolution_proposed: ["resolution_in_progress", "investigating", "cancelled"],
  resolution_in_progress: ["resolved", "investigating", "cancelled"],
  resolved: ["closed", "investigating"],
  closed: ["investigating"],
  pending_customer: ["investigating", "assigned", "cancelled"],
  pending_vendor: ["investigating", "cancelled"],
  pending_change: ["investigating", "cancelled"],
  pending_approval: ["investigating", "cancelled"],
  cancelled: [],
};

const REASON_REQUIRED = new Set([
  "pending_customer",
  "pending_vendor",
  "pending_change",
  "pending_approval",
  "cancelled",
  "resolved",
]);

export function nextStates(current: string): readonly string[] {
  return INCIDENT_TRANSITIONS[current] ?? [];
}

export function transitionNeedsReason(current: string, target: string): boolean {
  return (
    REASON_REQUIRED.has(target) ||
    ((current === "resolved" || current === "closed") && target === "investigating")
  );
}
