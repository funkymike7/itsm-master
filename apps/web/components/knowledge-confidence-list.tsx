import Link from "next/link";

import {
  KNOWLEDGE_CONFIDENCE_FLOOR,
  knowledgeConfidenceBand,
  knowledgeConfidencePercent,
} from "@/lib/knowledge-confidence";
import type { KnowledgeHit } from "@/lib/types";

const BAND_CLASS = {
  red: "border-l-status-critical bg-status-critical-soft text-status-critical",
  yellow: "border-l-[#7a5b00] bg-[#f7f0d8] text-[#7a5b00]",
  blue: "border-l-primary bg-primary-soft text-primary",
  green: "border-l-status-ok bg-status-ok-soft text-status-ok",
} as const;

const VISIBLE_HITS = 8;

export function KnowledgeConfidenceChip({ score }: { score: number }) {
  const percent = knowledgeConfidencePercent(score);
  const band = knowledgeConfidenceBand(percent);
  return (
    <span
      className={`inline-block rounded-sm border-l-4 px-2 py-0.5 text-xs font-medium ${BAND_CLASS[band]}`}
      data-testid="knowledge-confidence"
      data-confidence-band={band}
    >
      {percent}%
    </span>
  );
}

export function KnowledgeConfidenceList({ hits }: { hits: KnowledgeHit[] }) {
  const visible = [...hits]
    .filter((hit) => knowledgeConfidencePercent(hit.score) > KNOWLEDGE_CONFIDENCE_FLOOR)
    .sort((left, right) => right.score - left.score)
    .slice(0, VISIBLE_HITS);
  if (visible.length === 0) {
    return (
      <p className="text-muted-foreground" data-testid="knowledge-confidence-empty">
        No knowledge articles above {KNOWLEDGE_CONFIDENCE_FLOOR}% confidence.
      </p>
    );
  }
  return (
    <ul className="space-y-2" data-testid="knowledge-confidence-list">
      {visible.map((hit) => (
        <li key={hit.id}>
          <p className="font-mono">
            <Link
              className="text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              href={`/knowledge/${hit.id}`}
            >
              {hit.display_id}
            </Link>
          </p>
          <p>{hit.title || "Untitled"}</p>
          <p className="mt-1">
            <KnowledgeConfidenceChip score={hit.score} />
          </p>
        </li>
      ))}
    </ul>
  );
}
