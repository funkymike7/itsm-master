import type { ImpactTreeNode } from "@/lib/impact-tree";

export const NODE_WIDTH = 220;
export const NODE_HEIGHT = 64;
const GAP_X = 28;
const GAP_Y = 72;

export type LaidOutNode = {
  id: string;
  x: number;
  y: number;
  width: number;
  height: number;
  display_id: string;
  name: string;
  ci_class: string;
};

export type LaidOutEdge = {
  from: string;
  to: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
};

function subtreeWidth(node: ImpactTreeNode): number {
  if (node.children.length === 0) {
    return NODE_WIDTH;
  }
  const child = node.children.reduce((sum, item, index) => {
    return sum + subtreeWidth(item) + (index > 0 ? GAP_X : 0);
  }, 0);
  return Math.max(NODE_WIDTH, child);
}

function place(
  node: ImpactTreeNode,
  left: number,
  depth: number,
  nodes: LaidOutNode[],
  edges: LaidOutEdge[],
): LaidOutNode {
  const width = subtreeWidth(node);
  const laid: LaidOutNode = {
    id: node.id,
    x: left + width / 2 - NODE_WIDTH / 2,
    y: depth * (NODE_HEIGHT + GAP_Y),
    width: NODE_WIDTH,
    height: NODE_HEIGHT,
    display_id: node.display_id ?? node.id,
    name: node.name ?? "unnamed",
    ci_class: node.ci_class ?? "class unknown",
  };
  nodes.push(laid);
  let childLeft = left + (width - Math.max(NODE_WIDTH, width)) / 2;
  if (node.children.length > 0) {
    const childrenSpan = node.children.reduce((sum, item, index) => {
      return sum + subtreeWidth(item) + (index > 0 ? GAP_X : 0);
    }, 0);
    childLeft = left + (width - childrenSpan) / 2;
  }
  for (const child of node.children) {
    const childNode = place(child, childLeft, depth + 1, nodes, edges);
    edges.push({
      from: node.id,
      to: child.id,
      x1: laid.x + laid.width / 2,
      y1: laid.y + laid.height,
      x2: childNode.x + childNode.width / 2,
      y2: childNode.y,
    });
    childLeft += subtreeWidth(child) + GAP_X;
  }
  return laid;
}

/** Positions a CMDB impact forest for the architecture map. Not Grafana. */
export function layoutArchitecture(forest: ImpactTreeNode[]): {
  nodes: LaidOutNode[];
  edges: LaidOutEdge[];
  width: number;
  height: number;
} {
  const nodes: LaidOutNode[] = [];
  const edges: LaidOutEdge[] = [];
  let left = 0;
  for (const root of forest) {
    place(root, left, 0, nodes, edges);
    left += subtreeWidth(root) + GAP_X;
  }
  const width = nodes.reduce((max, node) => Math.max(max, node.x + node.width), 0);
  const height = nodes.reduce((max, node) => Math.max(max, node.y + node.height), 0);
  return { nodes, edges, width, height };
}
