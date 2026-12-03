import type { ImpactEdge, ImpactNode } from "@/lib/types";

export type ImpactTreeNode = ImpactNode & { children: ImpactTreeNode[] };

/** Nested list from a bounded impact graph. Not a canvas and not Grafana. */
export function impactForest(rootId: string, nodes: ImpactNode[], edges: ImpactEdge[]): ImpactTreeNode[] {
  const byId = new Map(nodes.map((node) => [node.id, { ...node, children: [] as ImpactTreeNode[] }]));
  const childIds = new Set<string>();
  for (const edge of edges) {
    const parent = byId.get(edge.from_id);
    const child = byId.get(edge.to_id);
    if (parent && child && edge.from_id !== edge.to_id) {
      parent.children.push(child);
      childIds.add(child.id);
    }
  }
  const root = byId.get(rootId);
  if (root) {
    return [root];
  }
  return [...byId.values()].filter((node) => !childIds.has(node.id));
}
