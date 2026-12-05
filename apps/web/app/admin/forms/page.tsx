import Link from "next/link";

import { NextPageLink } from "@/app/admin/admin-ui";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent } from "@/components/ui/card";
import { listOfferings } from "@/lib/api";
import { loadAdminPage } from "@/lib/admin-context";
import type { Offering } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function AdminFormsPage({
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
  const result = await listOfferings(ctx.token, cursor);
  const offerings: Offering[] = result.ok ? result.data.data : [];
  const nextCursor = result.ok ? result.data.next_cursor : null;

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Form revisions"
          description="Catalog form revisions from the FRM-001 API. Publish and test on the revision page. No form JavaScript. No workflow designer."
        />
        <Card>
          <CardContent className="space-y-4 pt-5">
            {!result.ok ? (
              <ProblemAlert problem={result.problem} />
            ) : offerings.length === 0 ? (
              <p className="text-sm text-muted-foreground">No offerings for this tenant.</p>
            ) : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="data-table w-full min-w-[32rem] text-left">
                  <caption className="sr-only">Offerings with form revisions</caption>
                  <thead className="bg-muted">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Offering
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Name
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        State
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {offerings.map((offering) => (
                      <tr key={offering.id} className="border-t border-border">
                        <td className="px-3 py-2">
                          <Link
                            className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            href={`/admin/forms/${offering.id}`}
                          >
                            {offering.display_id}
                          </Link>
                        </td>
                        <td className="px-3 py-2">{offering.name}</td>
                        <td className="px-3 py-2">
                          <StatusBadge label={offering.state ?? "unknown"} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <NextPageLink href="/admin/forms" cursor={nextCursor} />
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
