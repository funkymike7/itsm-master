import type { ImpactTreeNode } from "@/lib/impact-tree";

export function ImpactTree({ nodes }: { nodes: ImpactTreeNode[] }) {
  if (nodes.length === 0) {
    return <p className="text-sm text-muted-foreground">No impact nodes.</p>;
  }
  return (
    <ul className="space-y-1 text-sm">
      {nodes.map((node) => (
        <li key={node.id}>
          <span className="font-mono">{node.display_id ?? node.id}</span>{" "}
          {node.name ?? "unnamed"} · {node.ci_class ?? "class unknown"}
          {node.children.length > 0 ? (
            <div className="ml-4 mt-1 border-l border-border pl-3">
              <ImpactTree nodes={node.children} />
            </div>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
