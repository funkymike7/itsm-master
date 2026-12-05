import { BackLink } from "@/app/admin/admin-ui";
import { TenantSettingForm } from "@/app/admin/admin-forms";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getTenant } from "@/lib/api";
import { loadAdminPage } from "@/lib/admin-context";

export const dynamic = "force-dynamic";

export default async function AdminTenantDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const ctx = await loadAdminPage("Sign in to admin");
  if (!ctx.ok) {
    return ctx.node;
  }
  const { id } = await params;
  const result = await getTenant(ctx.token, id);
  if (!result.ok) {
    return (
      <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
        <ProblemAlert problem={result.problem} fallback="Tenant not visible to this caller." />
      </AppShell>
    );
  }
  const tenant = result.data;

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <header className="rounded-lg border border-border bg-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-mono text-sm text-muted-foreground">{tenant.slug}</p>
              <h1 className="mt-1 text-2xl font-semibold">{tenant.name}</h1>
            </div>
            <BackLink href="/admin/tenants" label="Back to tenants" />
          </div>
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-muted-foreground">id</dt>
              <dd className="font-mono text-xs">{tenant.id}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">record_version</dt>
              <dd className="font-mono">{tenant.record_version}</dd>
            </div>
          </dl>
        </header>
        <Card>
          <CardHeader>
            <CardTitle>Settings</CardTitle>
            <CardDescription>
              Seeded lab key is display_timezone. This form does not create tenants and does not
              send tenant_id.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <TenantSettingForm tenantId={tenant.id} />
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
