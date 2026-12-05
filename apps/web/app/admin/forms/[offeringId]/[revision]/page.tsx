import { FormPublishForm, FormTestForm } from "@/app/admin/admin-forms";
import { BackLink, JsonBlock } from "@/app/admin/admin-ui";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getOffering, getOfferingForm } from "@/lib/api";
import { loadAdminPage } from "@/lib/admin-context";
import { publishedFormLooksExecutable } from "@/lib/catalog-form";

export const dynamic = "force-dynamic";

export default async function AdminFormRevisionPage({
  params,
}: {
  params: Promise<{ offeringId: string; revision: string }>;
}) {
  const ctx = await loadAdminPage("Sign in to admin");
  if (!ctx.ok) {
    return ctx.node;
  }
  const { offeringId, revision: revisionRaw } = await params;
  const revisionNumber = Number.parseInt(revisionRaw, 10);
  if (Number.isNaN(revisionNumber)) {
    return (
      <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
        <ProblemAlert problem="Revision must be an integer." />
      </AppShell>
    );
  }
  const [offeringResult, formResult] = await Promise.all([
    getOffering(ctx.token, offeringId),
    getOfferingForm(ctx.token, offeringId, revisionNumber),
  ]);
  if (!formResult.ok) {
    return (
      <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
        <ProblemAlert problem={formResult.problem} fallback="Form revision not found." />
      </AppShell>
    );
  }
  const form = formResult.data;
  const offeringName = offeringResult.ok ? offeringResult.data.name : offeringId;
  const executable = publishedFormLooksExecutable(form.document);

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <header className="rounded-lg border border-border bg-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-mono text-sm text-muted-foreground">{offeringName}</p>
              <h1 className="mt-1 text-2xl font-semibold">Revision {form.revision}</h1>
            </div>
            <BackLink href={`/admin/forms/${offeringId}`} label="Back to revisions" />
          </div>
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-muted-foreground">Lifecycle</dt>
              <dd>
                <StatusBadge label={form.lifecycle} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">digest</dt>
              <dd className="break-all font-mono text-xs">{form.digest_sha256}</dd>
            </div>
          </dl>
        </header>
        {executable ? (
          <ProblemAlert problem={executable} />
        ) : (
          <Card>
            <CardHeader>
              <CardTitle>Document</CardTitle>
              <CardDescription>
                JSON Schema subset. Remote $ref and executable expressions stay rejected.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <JsonBlock value={form.document} />
            </CardContent>
          </Card>
        )}
        {form.lifecycle === "draft" && !executable ? (
          <Card>
            <CardHeader>
              <CardTitle>Publish</CardTitle>
            </CardHeader>
            <CardContent>
              <FormPublishForm offeringId={offeringId} revision={form.revision} />
            </CardContent>
          </Card>
        ) : null}
        {!executable ? (
          <Card>
            <CardHeader>
              <CardTitle>Test sample</CardTitle>
              <CardDescription>Does not create a request.</CardDescription>
            </CardHeader>
            <CardContent>
              <FormTestForm offeringId={offeringId} revision={form.revision} />
            </CardContent>
          </Card>
        ) : null}
      </div>
    </AppShell>
  );
}
