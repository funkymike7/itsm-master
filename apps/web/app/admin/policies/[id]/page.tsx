import { PolicyEvaluateForm } from "@/app/admin/admin-forms";
import { BackLink, JsonBlock } from "@/app/admin/admin-ui";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getPolicy } from "@/lib/api";
import { loadAdminPage } from "@/lib/admin-context";

export const dynamic = "force-dynamic";

export default async function AdminPolicyDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const ctx = await loadAdminPage("Sign in to admin");
  if (!ctx.ok) {
    return ctx.node;
  }
  const { id } = await params;
  const result = await getPolicy(ctx.token, id);
  if (!result.ok) {
    return (
      <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
        <ProblemAlert problem={result.problem} fallback="Policy not found for this tenant." />
      </AppShell>
    );
  }
  const policy = result.data;

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <header className="rounded-lg border border-border bg-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-mono text-sm text-muted-foreground">{policy.display_id}</p>
              <h1 className="mt-1 text-2xl font-semibold">{policy.policy_key}</h1>
            </div>
            <BackLink href="/admin/policies" label="Back to policies" />
          </div>
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-muted-foreground">Lifecycle</dt>
              <dd>
                <StatusBadge label={policy.lifecycle} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Current revision</dt>
              <dd className="font-mono">{policy.revision != null ? policy.revision : "—"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">digest</dt>
              <dd className="break-all font-mono text-xs">{policy.digest_sha256 ?? "—"}</dd>
            </div>
          </dl>
        </header>
        <Card>
          <CardHeader>
            <CardTitle>Bound revision document</CardTitle>
            <CardDescription>
              GET /api/v1/policies/{"{id}"} returns the current revision. There is no separate
              revision list GET. Publishing a new revision is out of this UI.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <JsonBlock value={policy.document ?? {}} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Dry-run evaluate</CardTitle>
            <CardDescription>
              POST /api/v1/policies/evaluate with lab JSON. Fail closed. This is not execute
              authorization.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <PolicyEvaluateForm policyId={policy.id} policyVersion={policy.revision} />
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
