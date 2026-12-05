import type { EventRecordLink } from "@/lib/types";

export function ItsmLinksList({ links }: { links: EventRecordLink[] }) {
  if (links.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">No ITSM record links on this event.</p>
    );
  }
  const byType = new Map<string, EventRecordLink[]>();
  for (const link of links) {
    const current = byType.get(link.related_type) ?? [];
    current.push(link);
    byType.set(link.related_type, current);
  }
  return (
    <div className="space-y-3 text-sm" data-itsm-links>
      <p className="text-muted-foreground">
        Event and ticket lifecycles stay independent. Closing a record does not clear the
        event.
      </p>
      {[...byType.entries()].map(([relatedType, rows]) => (
        <section key={relatedType}>
          <h3 className="font-medium">{relatedType}</h3>
          <ul className="mt-1 space-y-1">
            {rows.map((link) => (
              <li key={link.id} className="border-l border-primary pl-3">
                <span className="font-mono">{link.related_display_id || link.display_id}</span>{" "}
                {link.relationship_type} · {link.status}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
