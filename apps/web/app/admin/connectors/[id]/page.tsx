import { ConnectorDiagnosticsForm, ConnectorTestForm } from "@/app/admin/admin-forms";
import { BackLink, JsonBlock } from "@/app/admin/admin-ui";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getConnector } from "@/lib/api";
import { loadAdminPage } from "@/lib/admin-context";

export const dynamic = "force-dynamic";

export default async function AdminConnectorDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const ctx = await loadAdminPage("Sign in to admin");
  if (!ctx.ok) {
    return ctx.node;
  }
  const { id } = await params;
  const result = await getConnector(ctx.token, id);
  if (!result.ok) {
    return (
      <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
        <ProblemAlert problem={result.problem} fallback="Connector not found for this tenant." />
      </AppShell>
    );
  }
  const connector = result.data;

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <header className="rounded-lg border border-border bg-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-mono text-sm text-muted-foreground">{connector.display_id}</p>
              <h1 className="mt-1 text-2xl font-semibold">{connector.platform}</h1>
            </div>
            <BackLink href="/admin/connectors" label="Back to connectors" />
          </div>
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-muted-foreground">Mode</dt>
              <dd>
                <StatusBadge label={connector.mode} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Enabled</dt>
              <dd>{connector.enabled === false ? "disabled" : "enabled"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">credential_ref</dt>
              <dd className="font-mono text-xs">{connector.credential_ref ?? "—"}</dd>
            </div>
          </dl>
        </header>
        <Card>
          <CardHeader>
            <CardTitle>Test connection</CardTitle>
            <CardDescription>
              Mock in-process check. Not execute authorization. Live-read stays gated and skipped
              without access flags.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ConnectorTestForm connectorId={connector.id} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Diagnostics</CardTitle>
            <CardDescription>
              R0 read of an inventory target_id. Not execute authorization.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ConnectorDiagnosticsForm connectorId={connector.id} />
          </CardContent>
        </Card>
        {connector.capability_document ? (
          <Card>
            <CardHeader>
              <CardTitle>Capability document</CardTitle>
            </CardHeader>
            <CardContent>
              <JsonBlock value={connector.capability_document} />
            </CardContent>
          </Card>
        ) : null}
      </div>
    </AppShell>
  );
}
