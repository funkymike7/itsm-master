import { layerTitle } from "@/lib/architecture-chrome";
import type { ImpactTreeNode } from "@/lib/impact-tree";

export const NODE_WIDTH = 248;
export const NODE_HEIGHT = 96;
const GAP_X = 80;
const GAP_Y = 28;
const HEADER_H = 36;
const PAD = 20;

export type LaidOutNode = {
  id: string;
  x: number;
  y: number;
  width: number;
  height: number;
  depth: number;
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

export type LaidOutColumn = {
  depth: number;
  x: number;
  width: number;
  label: string;
  ci_class: string;
};

function subtreeHeight(node: ImpactTreeNode): number {
  if (node.children.length === 0) {
    return NODE_HEIGHT;
  }
  const child = node.children.reduce((sum, item, index) => {
    return sum + subtreeHeight(item) + (index > 0 ? GAP_Y : 0);
  }, 0);
  return Math.max(NODE_HEIGHT, child);
}

function place(
  node: ImpactTreeNode,
  depth: number,
  top: number,
  nodes: LaidOutNode[],
  edges: LaidOutEdge[],
): LaidOutNode {
  const span = subtreeHeight(node);
  const laid: LaidOutNode = {
    id: node.id,
    x: PAD + depth * (NODE_WIDTH + GAP_X),
    y: HEADER_H + top + span / 2 - NODE_HEIGHT / 2,
    width: NODE_WIDTH,
    height: NODE_HEIGHT,
    depth,
    display_id: node.display_id ?? node.id,
    name: node.name ?? "unnamed",
    ci_class: node.ci_class ?? "class unknown",
  };
  nodes.push(laid);
  let childTop = top;
  for (const child of node.children) {
    const childNode = place(child, depth + 1, childTop, nodes, edges);
    edges.push({
      from: node.id,
      to: child.id,
      x1: laid.x + laid.width,
      y1: laid.y + laid.height / 2,
      x2: childNode.x,
      y2: childNode.y + childNode.height / 2,
    });
    childTop += subtreeHeight(child) + GAP_Y;
  }
  return laid;
}

/** Positions a CMDB impact forest left-to-right by layer. Not Grafana. */
export function layoutArchitecture(forest: ImpactTreeNode[]): {
  nodes: LaidOutNode[];
  edges: LaidOutEdge[];
  columns: LaidOutColumn[];
  width: number;
  height: number;
} {
  const nodes: LaidOutNode[] = [];
  const edges: LaidOutEdge[] = [];
  let top = 0;
  for (const root of forest) {
    place(root, 0, top, nodes, edges);
    top += subtreeHeight(root) + GAP_Y;
  }
  const depths = [...new Set(nodes.map((node) => node.depth))].sort((a, b) => a - b);
  const columns: LaidOutColumn[] = depths.map((depth) => {
    const atDepth = nodes.filter((node) => node.depth === depth);
    const ciClass = atDepth[0]?.ci_class ?? "layer";
    return {
      depth,
      x: PAD + depth * (NODE_WIDTH + GAP_X) - 12,
      width: NODE_WIDTH + 24,
      label: layerTitle(ciClass),
      ci_class: ciClass,
    };
  });
  const width = nodes.reduce((max, node) => Math.max(max, node.x + node.width), 0) + PAD;
  const height = nodes.reduce((max, node) => Math.max(max, node.y + node.height), 0) + PAD;
  return { nodes, edges, columns, width, height };
}

export function elbowPath(edge: LaidOutEdge): string {
  const midX = (edge.x1 + edge.x2) / 2;
  return `M ${edge.x1} ${edge.y1} L ${midX} ${edge.y1} L ${midX} ${edge.y2} L ${edge.x2} ${edge.y2}`;
}
