import Link from "next/link";

import { AddRelationshipForm, MarkStaleForm } from "@/app/cmdb/detail-forms";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { getCmdbImpact, getCmdbItem, listCmdbItems, listCmdbRelationships } from "@/lib/api";
import { loadCmdbPage } from "@/lib/cmdb-session";

export const dynamic = "force-dynamic";

export default async function CmdbItemDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const ctx = await loadCmdbPage("Sign in to view a configuration item");
  if (!ctx.ok) {
    return ctx.node;
  }

  const { id } = await params;
  const itemResult = await getCmdbItem(ctx.token, id);
  if (!itemResult.ok) {
    return (
      <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
        <ProblemAlert
          problem={itemResult.problem}
          fallback="Configuration item not found for this tenant."
        />
      </AppShell>
    );
  }

  const item = itemResult.data;
  const [peersResult, relsResult, impactResult] = await Promise.all([
    listCmdbItems(ctx.token),
    listCmdbRelationships(ctx.token, { fromItemId: item.id }),
    getCmdbImpact(ctx.token, item.id),
  ]);
  const peers = peersResult.ok ? peersResult.data.data : [];
  const relationships = relsResult.ok ? relsResult.data.data : [];
  const impact = impactResult.ok ? impactResult.data : null;

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <header className="overflow-hidden rounded-lg border border-border bg-card">
          <div className="bg-primary px-4 py-2 text-primary-foreground">
            <p className="font-mono text-xs uppercase tracking-wide">{item.display_id}</p>
          </div>
          <div className="space-y-4 px-4 py-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h1 className="text-2xl font-semibold">{item.name}</h1>
                <p className="mt-1 font-mono text-sm text-muted-foreground">{item.ci_class}</p>
              </div>
              <div className="flex flex-wrap gap-3">
                <Button asChild>
                  <Link href={`/cmdb/${item.id}/edit`}>Edit item</Link>
                </Button>
                <Link
                  href="/cmdb"
                  className="inline-flex h-9 items-center text-sm text-muted-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  Back to CMDB
                </Link>
              </div>
            </div>
            <dl className="grid gap-3 text-sm sm:grid-cols-4">
              <div>
                <dt className="text-muted-foreground">Lifecycle</dt>
                <dd>
                  <StatusBadge label={item.lifecycle ?? "unknown"} />
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Reconciliation</dt>
                <dd>
                  <StatusBadge label={item.reconciliation_status ?? "unknown"} />
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Source</dt>
                <dd className="font-mono text-xs">{item.source ?? "—"}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">External id</dt>
                <dd className="font-mono text-xs">{item.external_id ?? "—"}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Environment</dt>
                <dd>{item.environment || "—"}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Owner</dt>
                <dd>{item.owner || "—"}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Version</dt>
                <dd>{item.version || "—"}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">Confidence</dt>
                <dd className="font-mono">{item.confidence ?? "—"}</dd>
              </div>
            </dl>
            <p className="text-xs text-muted-foreground">
              Tenant comes from the verified token. Topology maps stay on NOC. This workspace is not
              Grafana. This UI does not call the executions API.
            </p>
          </div>
        </header>

        <div className="grid gap-6 lg:grid-cols-2">
          <article className="overflow-hidden rounded-lg border border-border bg-card">
            <header className="bg-primary px-4 py-2 text-primary-foreground">
              <h2 className="text-sm font-semibold">Outbound relationships</h2>
            </header>
            <div className="space-y-4 px-4 py-4">
              {!relsResult.ok ? (
                <ProblemAlert problem={relsResult.problem} />
              ) : relationships.length === 0 ? (
                <p className="text-sm text-muted-foreground">No outbound relationships.</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {relationships.map((rel) => (
                    <li key={rel.id} className="rounded-md border border-border px-3 py-2">
                      <span className="font-mono text-xs">{rel.display_id}</span>
                      <span className="mx-2 text-muted-foreground">{rel.rel_type}</span>
                      <Link
                        className="font-mono text-xs text-primary underline underline-offset-2 hover:text-primary-hover"
                        href={`/cmdb/${rel.to_item_id}`}
                      >
                        {rel.to_item_id}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
              <AddRelationshipForm fromItemId={item.id} items={peers} />
            </div>
          </article>

          <article className="overflow-hidden rounded-lg border border-border bg-card">
            <header className="bg-primary px-4 py-2 text-primary-foreground">
              <h2 className="text-sm font-semibold">Bounded impact</h2>
            </header>
            <div className="space-y-3 px-4 py-4">
              {!impactResult.ok ? (
                <ProblemAlert problem={impactResult.problem} />
              ) : !impact || impact.nodes.length === 0 ? (
                <p className="text-sm text-muted-foreground">No impact neighborhood.</p>
              ) : (
                <ul className="space-y-1 text-sm">
                  {impact.nodes.map((node) => (
                    <li key={node.id}>
                      <Link
                        className="font-mono text-primary underline underline-offset-2 hover:text-primary-hover"
                        href={`/cmdb/${node.id}`}
                      >
                        {node.display_id ?? node.id}
                      </Link>
                      <span className="ml-2 text-muted-foreground">
                        {node.name ?? "unnamed"} · {node.ci_class ?? "class unknown"}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="text-xs text-muted-foreground">
                Nested list of GET /cmdb/items/{"{id}"}/impact. Pan/zoom map stays on NOC Topology.
                No graph vendor.
              </p>
            </div>
          </article>
        </div>

        <article className="overflow-hidden rounded-lg border border-border bg-card">
          <header className="bg-primary px-4 py-2 text-primary-foreground">
            <h2 className="text-sm font-semibold">Stale flag</h2>
          </header>
          <div className="px-4 py-4">
            <MarkStaleForm
              id={item.id}
              recordVersion={item.record_version}
              lifecycle={item.lifecycle}
            />
          </div>
        </article>
      </div>
    </AppShell>
  );
}
