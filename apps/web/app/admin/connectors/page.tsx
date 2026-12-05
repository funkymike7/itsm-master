import Link from "next/link";

import { NextPageLink } from "@/app/admin/admin-ui";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent } from "@/components/ui/card";
import { listConnectors } from "@/lib/api";
import { loadAdminPage } from "@/lib/admin-context";
import type { Connector } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function AdminConnectorsPage({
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
  const result = await listConnectors(ctx.token, cursor);
  const connectors: Connector[] = result.ok ? result.data.data : [];
  const nextCursor = result.ok ? result.data.next_cursor : null;

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Connectors"
          description="Registered connectors for this tenant. Test-connection is not execute authorization. This page does not create live targets."
        />
        <Card>
          <CardContent className="space-y-4 pt-5">
            {!result.ok ? (
              <ProblemAlert problem={result.problem} />
            ) : connectors.length === 0 ? (
              <p className="text-sm text-muted-foreground">No connectors for this tenant.</p>
            ) : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="data-table w-full min-w-[36rem] text-left">
                  <caption className="sr-only">Connectors for the signed-in tenant</caption>
                  <thead className="bg-muted">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-medium">
                        ID
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Platform
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Mode
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Enabled
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {connectors.map((connector) => (
                      <tr key={connector.id} className="border-t border-border">
                        <td className="px-3 py-2">
                          <Link
                            className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            href={`/admin/connectors/${connector.id}`}
                          >
                            {connector.display_id}
                          </Link>
                        </td>
                        <td className="px-3 py-2">{connector.platform}</td>
                        <td className="px-3 py-2">
                          <StatusBadge label={connector.mode} />
                        </td>
                        <td className="px-3 py-2 text-sm">
                          {connector.enabled === false ? "disabled" : "enabled"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <NextPageLink href="/admin/connectors" cursor={nextCursor} />
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
