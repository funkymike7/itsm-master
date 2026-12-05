import { KnowledgeConfidenceChip } from "@/components/knowledge-confidence-list";
import type { CatalogKnowledgeHit } from "@/lib/catalog-knowledge";

export function CatalogKnowledgePanel({ hits }: { hits: CatalogKnowledgeHit[] }) {
  if (hits.length === 0) {
    return (
      <p className="text-sm text-muted-foreground" data-testid="catalog-knowledge-empty">
        No published articles for this query.
      </p>
    );
  }
  return (
    <ul className="space-y-3" data-testid="catalog-knowledge-hits">
      {hits.map((hit) => (
        <li key={hit.id} className="rounded-md border border-border px-3 py-2">
          <p className="font-mono text-sm">{hit.display_id}</p>
          <p className="text-sm">{hit.title}</p>
          {hit.error_codes.length > 0 ? (
            <p className="text-xs text-muted-foreground">error codes {hit.error_codes.join(", ")}</p>
          ) : null}
          <p className="mt-1">
            <KnowledgeConfidenceChip score={hit.score} />
          </p>
        </li>
      ))}
    </ul>
  );
}
