import Link from "next/link";

import { BackLink } from "@/app/admin/admin-ui";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getOffering, listOfferingForms } from "@/lib/api";
import { loadAdminPage } from "@/lib/admin-context";

export const dynamic = "force-dynamic";

export default async function AdminOfferingFormsPage({
  params,
}: {
  params: Promise<{ offeringId: string }>;
}) {
  const ctx = await loadAdminPage("Sign in to admin");
  if (!ctx.ok) {
    return ctx.node;
  }
  const { offeringId } = await params;
  const [offeringResult, formsResult] = await Promise.all([
    getOffering(ctx.token, offeringId),
    listOfferingForms(ctx.token, offeringId),
  ]);
  if (!offeringResult.ok) {
    return (
      <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
        <ProblemAlert problem={offeringResult.problem} fallback="Offering not found." />
      </AppShell>
    );
  }
  const offering = offeringResult.data;
  const revisions = formsResult.ok ? formsResult.data.data : [];

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <header className="rounded-lg border border-border bg-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-mono text-sm text-muted-foreground">{offering.display_id}</p>
              <h1 className="mt-1 text-2xl font-semibold">{offering.name} forms</h1>
            </div>
            <BackLink href="/admin/forms" label="Back to offerings" />
          </div>
        </header>
        <Card>
          <CardHeader>
            <CardTitle>Revisions</CardTitle>
            <CardDescription>
              Immutable JSON Schema subset. Publish drafts and test samples on a revision. No
              executable expressions.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {!formsResult.ok ? (
              <ProblemAlert problem={formsResult.problem} />
            ) : revisions.length === 0 ? (
              <p className="text-sm text-muted-foreground">No form revisions for this offering.</p>
            ) : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="data-table w-full min-w-[32rem] text-left">
                  <caption className="sr-only">Form revisions</caption>
                  <thead className="bg-muted">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Revision
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Lifecycle
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Digest
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {revisions.map((revision) => (
                      <tr key={revision.id} className="border-t border-border">
                        <td className="px-3 py-2">
                          <Link
                            className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            href={`/admin/forms/${offering.id}/${revision.revision}`}
                          >
                            {revision.revision}
                          </Link>
                        </td>
                        <td className="px-3 py-2">
                          <StatusBadge label={revision.lifecycle} />
                        </td>
                        <td className="break-all px-3 py-2 font-mono text-xs">
                          {revision.digest_sha256}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
