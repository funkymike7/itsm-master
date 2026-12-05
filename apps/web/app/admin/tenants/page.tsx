import Link from "next/link";

import { NextPageLink } from "@/app/admin/admin-ui";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { Card, CardContent } from "@/components/ui/card";
import { formatApiError, listTenants } from "@/lib/api";
import { loadAdminPage } from "@/lib/admin-context";
import type { Tenant } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function AdminTenantsPage({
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
  const result = await listTenants(ctx.token, cursor);
  const tenants: Tenant[] = result.ok ? result.data.data : [];
  const nextCursor = result.ok ? result.data.next_cursor : null;

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Tenants"
          description="GET /api/v1/tenants returns tenants the caller may see (usually one). Tenant comes from the JWT. Lab seed still cannot mint a third real customer tenant."
        />
        <Card>
          <CardContent className="space-y-4 pt-5">
            {!result.ok ? (
              <ProblemAlert problem={result.problem} />
            ) : tenants.length === 0 ? (
              <p className="text-sm text-muted-foreground">No tenants visible to this caller.</p>
            ) : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="data-table w-full min-w-[32rem] text-left">
                  <caption className="sr-only">Tenants visible to the signed-in subject</caption>
                  <thead className="bg-muted">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Name
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Slug
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        ID
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {tenants.map((tenant) => (
                      <tr key={tenant.id} className="border-t border-border">
                        <td className="px-3 py-2">
                          <Link
                            className="underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            href={`/admin/tenants/${tenant.id}`}
                          >
                            {tenant.name}
                          </Link>
                        </td>
                        <td className="px-3 py-2 font-mono text-sm">{tenant.slug}</td>
                        <td className="px-3 py-2 font-mono text-xs">{tenant.id}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <NextPageLink href="/admin/tenants" cursor={nextCursor} />
            {result.ok ? null : (
              <p className="text-xs text-muted-foreground">{formatApiError(result)}</p>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
