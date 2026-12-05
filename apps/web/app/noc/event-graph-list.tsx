import type { EventGraphNeighborhood } from "@/lib/types";

export function EventGraphList({
  neighborhood,
  focusId,
}: {
  neighborhood: EventGraphNeighborhood;
  focusId: string;
}) {
  if (neighborhood.nodes.length === 0) {
    return <p className="text-sm text-muted-foreground">No related events.</p>;
  }
  const byId = new Map(neighborhood.nodes.map((node) => [node.id, node]));
  const outgoing = neighborhood.edges.filter((edge) => edge.source_event_id === focusId);
  const incoming = neighborhood.edges.filter((edge) => edge.target_event_id === focusId);
  return (
    <div className="space-y-3 text-sm">
      <section>
        <h3 className="font-medium">Outgoing</h3>
        {outgoing.length === 0 ? (
          <p className="text-muted-foreground">No outgoing edges.</p>
        ) : (
          <ul className="mt-1 space-y-1">
            {outgoing.map((edge) => {
              const peer = byId.get(edge.target_event_id);
              return (
                <li key={edge.id} className="border-l border-border pl-3">
                  <span className="font-mono">{peer?.display_id ?? edge.target_event_id}</span>{" "}
                  {peer?.summary ?? "related event"} · {edge.relationship_type}
                </li>
              );
            })}
          </ul>
        )}
      </section>
      <section>
        <h3 className="font-medium">Incoming (derived inverse)</h3>
        {incoming.length === 0 ? (
          <p className="text-muted-foreground">No incoming edges.</p>
        ) : (
          <ul className="mt-1 space-y-1">
            {incoming.map((edge) => {
              const peer = byId.get(edge.source_event_id);
              return (
                <li key={edge.id} className="border-l border-border pl-3">
                  <span className="font-mono">{peer?.display_id ?? edge.source_event_id}</span>{" "}
                  {peer?.summary ?? "related event"} ·{" "}
                  {edge.inverse_view_type ?? edge.view_type ?? edge.relationship_type}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
