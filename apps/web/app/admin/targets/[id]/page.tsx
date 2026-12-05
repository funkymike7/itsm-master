import { TargetDiagnosticsForm } from "@/app/admin/admin-forms";
import { BackLink, JsonBlock } from "@/app/admin/admin-ui";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getTarget } from "@/lib/api";
import { loadAdminPage } from "@/lib/admin-context";

export const dynamic = "force-dynamic";

export default async function AdminTargetDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const ctx = await loadAdminPage("Sign in to admin");
  if (!ctx.ok) {
    return ctx.node;
  }
  const { id } = await params;
  const result = await getTarget(ctx.token, id);
  if (!result.ok) {
    return (
      <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
        <ProblemAlert problem={result.problem} fallback="Target not found for this tenant." />
      </AppShell>
    );
  }
  const target = result.data;

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <header className="rounded-lg border border-border bg-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-mono text-sm text-muted-foreground">{target.display_id}</p>
              <h1 className="mt-1 text-2xl font-semibold">{target.target_id}</h1>
            </div>
            <BackLink href="/admin/targets" label="Back to targets" />
          </div>
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-muted-foreground">Environment</dt>
              <dd>
                <StatusBadge label={target.environment} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Platform</dt>
              <dd>{target.platform ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">connector_id</dt>
              <dd className="font-mono text-xs">{target.connector_id}</dd>
            </div>
          </dl>
        </header>
        <Card>
          <CardHeader>
            <CardTitle>Diagnostics</CardTitle>
            <CardDescription>
              R0 diagnostics for this listed inventory UUID. Not execute authorization. This page
              does not create live targets.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <TargetDiagnosticsForm targetUuid={target.id} />
          </CardContent>
        </Card>
        {target.labels ? (
          <Card>
            <CardHeader>
              <CardTitle>Labels</CardTitle>
            </CardHeader>
            <CardContent>
              <JsonBlock value={target.labels} />
            </CardContent>
          </Card>
        ) : null}
      </div>
    </AppShell>
  );
}
