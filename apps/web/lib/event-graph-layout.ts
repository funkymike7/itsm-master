import type { EventGraphNeighborhood, EventGraphNode } from "@/lib/types";

export const NODE_WIDTH = 248;
export const NODE_HEIGHT = 96;
const GAP_X = 88;
const GAP_Y = 28;
const HEADER_H = 36;
const PAD = 20;

export type GraphLaidOutNode = EventGraphNode & {
  x: number;
  y: number;
  width: number;
  height: number;
  depth: number;
};

export type GraphLaidOutEdge = {
  id: string;
  from: string;
  to: string;
  label: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
};

export type GraphLaidOutColumn = {
  depth: number;
  x: number;
  width: number;
  label: string;
};

function hopsFromFocus(
  focusId: string,
  neighborhood: EventGraphNeighborhood,
): Map<string, number> {
  const hops = new Map<string, number>([[focusId, 0]]);
  const adjacency = new Map<string, string[]>();
  for (const edge of neighborhood.edges) {
    const source = adjacency.get(edge.source_event_id) ?? [];
    source.push(edge.target_event_id);
    adjacency.set(edge.source_event_id, source);
    const target = adjacency.get(edge.target_event_id) ?? [];
    target.push(edge.source_event_id);
    adjacency.set(edge.target_event_id, target);
  }
  const queue = [focusId];
  while (queue.length > 0) {
    const current = queue.shift();
    if (!current) {
      break;
    }
    const depth = hops.get(current) ?? 0;
    for (const peer of adjacency.get(current) ?? []) {
      if (hops.has(peer)) {
        continue;
      }
      hops.set(peer, depth + 1);
      queue.push(peer);
    }
  }
  for (const node of neighborhood.nodes) {
    if (!hops.has(node.id)) {
      hops.set(node.id, 0);
    }
  }
  return hops;
}

export function layoutEventGraph(
  neighborhood: EventGraphNeighborhood,
  focusId: string,
): {
  nodes: GraphLaidOutNode[];
  edges: GraphLaidOutEdge[];
  columns: GraphLaidOutColumn[];
  width: number;
  height: number;
} {
  const hops = hopsFromFocus(focusId, neighborhood);
  const columns = new Map<number, EventGraphNode[]>();
  for (const node of neighborhood.nodes) {
    const depth = hops.get(node.id) ?? 0;
    const list = columns.get(depth) ?? [];
    list.push(node);
    columns.set(depth, list);
  }
  const depths = [...columns.keys()].sort((a, b) => a - b);
  const laidNodes: GraphLaidOutNode[] = [];
  const byId = new Map<string, GraphLaidOutNode>();
  let maxRows = 1;
  for (const depth of depths) {
    const list = columns.get(depth) ?? [];
    maxRows = Math.max(maxRows, list.length);
    list.forEach((node, index) => {
      const laid: GraphLaidOutNode = {
        ...node,
        x: PAD + depth * (NODE_WIDTH + GAP_X),
        y: HEADER_H + index * (NODE_HEIGHT + GAP_Y),
        width: NODE_WIDTH,
        height: NODE_HEIGHT,
        depth,
      };
      laidNodes.push(laid);
      byId.set(node.id, laid);
    });
  }
  const laidEdges: GraphLaidOutEdge[] = [];
  for (const edge of neighborhood.edges) {
    const from = byId.get(edge.source_event_id);
    const to = byId.get(edge.target_event_id);
    if (!from || !to) {
      continue;
    }
    laidEdges.push({
      id: edge.id,
      from: from.id,
      to: to.id,
      label: edge.relationship_type,
      x1: from.x + from.width,
      y1: from.y + from.height / 2,
      x2: to.x,
      y2: to.y + to.height / 2,
    });
  }
  const columnMeta: GraphLaidOutColumn[] = depths.map((depth) => ({
    depth,
    x: PAD + depth * (NODE_WIDTH + GAP_X) - 12,
    width: NODE_WIDTH + 24,
    label: depth === 0 ? "Focus" : `Hop ${depth}`,
  }));
  return {
    nodes: laidNodes,
    edges: laidEdges,
    columns: columnMeta,
    width: PAD * 2 + Math.max(1, depths.length) * (NODE_WIDTH + GAP_X),
    height: HEADER_H + maxRows * (NODE_HEIGHT + GAP_Y),
  };
}

export function elbowPath(edge: GraphLaidOutEdge): string {
  const midX = (edge.x1 + edge.x2) / 2;
  return `M ${edge.x1} ${edge.y1} L ${midX} ${edge.y1} L ${midX} ${edge.y2} L ${edge.x2} ${edge.y2}`;
}
