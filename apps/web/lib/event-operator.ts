/** Operator fields stored on an event. The signed-in subject is the owner. */

export type EventOperator = {
  owner: string | null;
  acknowledgedBy: string | null;
};

export function eventOperator(extensions: unknown): EventOperator {
  if (!extensions || typeof extensions !== "object") {
    return { owner: null, acknowledgedBy: null };
  }
  const operator = (extensions as Record<string, unknown>).operator;
  if (!operator || typeof operator !== "object") {
    return { owner: null, acknowledgedBy: null };
  }
  const record = operator as Record<string, unknown>;
  const owner = typeof record.owner === "string" ? record.owner.trim() : "";
  const acknowledgedBy =
    typeof record.acknowledged_by === "string" ? record.acknowledged_by.trim() : "";
  return {
    owner: owner || null,
    acknowledgedBy: acknowledgedBy || null,
  };
}

export function ownerLabel(owner: string, viewerSub: string, viewerEmail: string | null): string {
  if (owner === viewerSub) {
    return viewerEmail?.trim() || "you";
  }
  return owner;
}
