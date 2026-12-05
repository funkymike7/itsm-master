import Link from "next/link";

import { NextPageLink } from "@/app/admin/admin-ui";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent } from "@/components/ui/card";
import { listPolicies } from "@/lib/api";
import { loadAdminPage } from "@/lib/admin-context";
import type { RemediationPolicy } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function AdminPoliciesPage({
  searchParams,
}: {
  searchParams: Promise<{ cursor?: string }>;
}) {
  const ctx = await loadAdminPage("Sign in to admin");
  if (!ctx.ok) {
    return ctx.node;
  }
  const params = await searchParams;
  const cursor = params.cursor?.trim() || undefined;
  const result = await listPolicies(ctx.token, cursor);
  const policies: RemediationPolicy[] = result.ok ? result.data.data : [];
  const nextCursor = result.ok ? result.data.next_cursor : null;

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Policies"
          description="Bound remediation policies. Dry-run evaluate is on the detail page. Evaluate is not silent execute and is not execute authorization."
        />
        <Card>
          <CardContent className="space-y-4 pt-5">
            {!result.ok ? (
              <ProblemAlert problem={result.problem} />
            ) : policies.length === 0 ? (
              <p className="text-sm text-muted-foreground">No policies for this tenant.</p>
            ) : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="data-table w-full min-w-[36rem] text-left">
                  <caption className="sr-only">Remediation policies</caption>
                  <thead className="bg-muted">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-medium">
                        ID
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Key
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Lifecycle
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Revision
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {policies.map((policy) => (
                      <tr key={policy.id} className="border-t border-border">
                        <td className="px-3 py-2">
                          <Link
                            className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            href={`/admin/policies/${policy.id}`}
                          >
                            {policy.display_id}
                          </Link>
                        </td>
                        <td className="px-3 py-2 font-mono text-sm">{policy.policy_key}</td>
                        <td className="px-3 py-2">
                          <StatusBadge label={policy.lifecycle} />
                        </td>
                        <td className="px-3 py-2 font-mono">
                          {policy.revision != null ? policy.revision : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <NextPageLink href="/admin/policies" cursor={nextCursor} />
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
