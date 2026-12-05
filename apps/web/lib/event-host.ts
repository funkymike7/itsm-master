/** Host for an event, taken from the CI the event is about. */

export type EventHostItem = {
  id: string;
  name: string;
  displayId: string;
  ciClass: string;
  externalId?: string;
};

export type EventHostEdge = {
  fromId: string;
  toId: string;
  relType: string;
};

export type EventHost = {
  name: string;
  cmdbId: string;
  displayId: string;
};

const HOST_CLASSES = new Set([
  "linux_virtual_machine",
  "windows_virtual_machine",
  "aws_virtual_machine",
  "azure_virtual_machine",
]);

export function eventHost(
  event: { resource?: Record<string, unknown> | null },
  items: EventHostItem[],
  edges: EventHostEdge[],
): EventHost | null {
  const identity =
    typeof event.resource?.identity === "string" ? event.resource.identity.trim() : "";
  if (!identity) {
    return null;
  }
  const byId = new Map(items.map((item) => [item.id, item]));
  const subject = items.find((item) => item.externalId === identity);
  if (!subject) {
    return null;
  }
  const runsOnHost = (itemId: string) => {
    const edge = edges.find(
      (candidate) => candidate.relType === "runs_on" && candidate.fromId === itemId,
    );
    const target = edge ? byId.get(edge.toId) : undefined;
    return target && HOST_CLASSES.has(target.ciClass) ? target : undefined;
  };
  let host = runsOnHost(subject.id);
  if (!host && HOST_CLASSES.has(subject.ciClass)) {
    host = subject;
  }
  if (!host) {
    for (const edge of edges) {
      const tied =
        edge.toId === subject.id &&
        (edge.relType === "provides_service" || edge.relType === "depends_on");
      const via = tied ? runsOnHost(edge.fromId) : undefined;
      if (via) {
        host = via;
        break;
      }
    }
  }
  if (!host) {
    return null;
  }
  return { name: host.name, cmdbId: host.id, displayId: host.displayId };
}
