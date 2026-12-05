/** Restricted knowledge hits for the catalog self-service panel. */

export const CATALOG_KNOWLEDGE_ALLOWED = [
  "id",
  "display_id",
  "title",
  "error_codes",
  "score",
] as const;

export const CATALOG_KNOWLEDGE_DENIED = [
  "score_breakdown",
  "hypotheses",
  "observations",
  "missing_evidence",
  "extracted_context",
  "tools_used",
  "citation_revision_ids",
  "investigation",
  "investigations",
  "investigation_id",
  "investigation_trace",
  "trace",
  "traces",
  "package",
  "package_diff",
  "package_diffs",
  "diff",
  "diffs",
  "execution",
  "execution_log",
  "execution_logs",
  "logs",
  "log",
] as const;

export type CatalogKnowledgeHit = {
  id: string;
  display_id: string;
  title: string;
  error_codes: string[];
  score: number;
};

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return null;
  }
  return value as Record<string, unknown>;
}

function stringList(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.filter((item): item is string => typeof item === "string");
}

/**
 * Drop investigation traces, package diffs, execution logs, and any other
 * internal-evidence keys. Catalog must not render those fields even if the
 * search payload includes them.
 */
export function restrictCatalogKnowledge(hits: unknown): CatalogKnowledgeHit[] {
  if (!Array.isArray(hits)) {
    return [];
  }
  const out: CatalogKnowledgeHit[] = [];
  for (const hit of hits) {
    const rec = asRecord(hit);
    if (!rec) {
      continue;
    }
    const id = typeof rec.id === "string" ? rec.id : "";
    const displayId = typeof rec.display_id === "string" ? rec.display_id : "";
    if (!id || !displayId) {
      continue;
    }
    out.push({
      id,
      display_id: displayId,
      title: typeof rec.title === "string" && rec.title.trim() ? rec.title : "Untitled",
      error_codes: stringList(rec.error_codes),
      score: typeof rec.score === "number" ? rec.score : 0,
    });
  }
  return out;
}
