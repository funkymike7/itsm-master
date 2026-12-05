/** Parse a JSON object and drop tenant_id so it cannot be sent as authority. */

export type JsonObjectParse =
  | { ok: true; value: Record<string, unknown> }
  | { ok: false; error: string };

export function parseJsonObject(raw: string): JsonObjectParse {
  const text = raw.trim();
  if (!text) {
    return { ok: true, value: {} };
  }
  try {
    const parsed: unknown = JSON.parse(text);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return { ok: false, error: "Value must be a JSON object." };
    }
    const value = { ...(parsed as Record<string, unknown>) };
    delete value.tenant_id;
    return { ok: true, value };
  } catch {
    return { ok: false, error: "JSON is not valid." };
  }
}

export const LAB_POLICY_EVALUATE_EXAMPLE = `{
  "target_id": "ci-lab-workload",
  "environment": "lab",
  "risk": "R0",
  "capability": "collect_diagnostics",
  "artifact_digest": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "parameter_digest": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
}`;
