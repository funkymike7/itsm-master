import type { ImpactEdge, ImpactNode } from "@/lib/types";

export type ImpactTreeNode = ImpactNode & { children: ImpactTreeNode[] };

/** Nested list from a bounded impact graph. Not a canvas and not Grafana. */
export function impactForest(rootId: string, nodes: ImpactNode[], edges: ImpactEdge[]): ImpactTreeNode[] {
  const byId = new Map(nodes.map((node) => [node.id, { ...node, children: [] as ImpactTreeNode[] }]));
  const adj = new Map<string, string[]>();
  const addEdge = (from: string, to: string) => {
    const list = adj.get(from) ?? [];
    list.push(to);
    adj.set(from, list);
  };
  for (const edge of edges) {
    if (edge.from_id === edge.to_id) {
      continue;
    }
    addEdge(edge.from_id, edge.to_id);
    addEdge(edge.to_id, edge.from_id);
  }
  const visited = new Set<string>();
  const attach = (id: string): ImpactTreeNode | null => {
    const node = byId.get(id);
    if (!node || visited.has(id)) {
      return null;
    }
    visited.add(id);
    for (const neighbor of adj.get(id) ?? []) {
      const child = attach(neighbor);
      if (child) {
        node.children.push(child);
      }
    }
    return node;
  };
  const root = attach(rootId);
  if (root) {
    return [root];
  }
  return [...byId.values()].filter((node) => !visited.has(node.id));
}
