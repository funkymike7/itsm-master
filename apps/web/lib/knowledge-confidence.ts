/** Turn the existing hybrid search score into a colored confidence percent. */

export const KNOWLEDGE_CONFIDENCE_FLOOR = 50;

export type KnowledgeConfidenceBand = "red" | "yellow" | "blue" | "green";

export function knowledgeConfidencePercent(score: number): number {
  if (!Number.isFinite(score) || score <= 0) {
    return 0;
  }
  return Math.round(Math.min(score, 1) * 100);
}

/** Red under 25, yellow under 50, blue under 75, green from 75 upward. */
export function knowledgeConfidenceBand(percent: number): KnowledgeConfidenceBand {
  if (percent < 25) {
    return "red";
  }
  if (percent < 50) {
    return "yellow";
  }
  if (percent < 75) {
    return "blue";
  }
  return "green";
}
