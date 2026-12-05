import Link from "next/link";

import { NextPageLink } from "@/app/admin/admin-ui";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent } from "@/components/ui/card";
import { listTargets } from "@/lib/api";
import { loadAdminPage } from "@/lib/admin-context";
import type { LabTarget } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function AdminTargetsPage({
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
  const result = await listTargets(ctx.token, cursor);
  const targets: LabTarget[] = result.ok ? result.data.data : [];
  const nextCursor = result.ok ? result.data.next_cursor : null;

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Targets"
          description="Authorized lab inventory. This UI lists existing rows only. Live target create is out. Diagnostics is not execute authorization."
        />
        <Card>
          <CardContent className="space-y-4 pt-5">
            {!result.ok ? (
              <ProblemAlert problem={result.problem} />
            ) : targets.length === 0 ? (
              <p className="text-sm text-muted-foreground">No inventory targets for this tenant.</p>
            ) : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="data-table w-full min-w-[36rem] text-left">
                  <caption className="sr-only">Lab inventory targets</caption>
                  <thead className="bg-muted">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-medium">
                        ID
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        target_id
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Platform
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Environment
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {targets.map((target) => (
                      <tr key={target.id} className="border-t border-border">
                        <td className="px-3 py-2">
                          <Link
                            className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            href={`/admin/targets/${target.id}`}
                          >
                            {target.display_id}
                          </Link>
                        </td>
                        <td className="px-3 py-2 font-mono text-sm">{target.target_id}</td>
                        <td className="px-3 py-2">{target.platform ?? "—"}</td>
                        <td className="px-3 py-2">
                          <StatusBadge label={target.environment} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <NextPageLink href="/admin/targets" cursor={nextCursor} />
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
