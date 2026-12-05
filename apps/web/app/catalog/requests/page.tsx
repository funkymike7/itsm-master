import Link from "next/link";

import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { fetchMe, listRequests } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";
import type { ServiceRequest } from "@/lib/types";

export const dynamic = "force-dynamic";

const STATES = [
  "",
  "submitted",
  "awaiting_approval",
  "fulfilling",
  "fulfilled",
  "rejected",
  "cancelled",
];

export default async function CatalogRequestsPage({
  searchParams,
}: {
  searchParams: Promise<{ state?: string; cursor?: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to track requests"
        description="Request tracking uses GET /api/v1/requests. Tenant comes from the verified token."
      />
    );
  }
  let me;
  try {
    me = await fetchMe(session.access_token);
  } catch {
    me = null;
  }
  if (!me) {
    return (
      <SignInWall title="Session unusable" description="GET /me returned 401. Sign in again." />
    );
  }

  const params = await searchParams;
  const state = params.state?.trim() ?? "";
  const cursor = params.cursor?.trim() || undefined;
  const result = await listRequests(session.access_token, {
    state: state || undefined,
    cursor,
  });
  const requests: ServiceRequest[] = result.ok ? result.data.data : [];
  const nextCursor = result.ok ? result.data.next_cursor : null;

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Requests"
          description="Track service requests for this tenant. Work orders stay linked from a request. This UI does not call the executions API."
          action={
            <Button asChild variant="outline">
              <Link href="/catalog">Browse offerings</Link>
            </Button>
          }
        />
        <Card>
          <CardContent className="space-y-4 pt-5">
            <form method="get" className="flex flex-wrap items-end gap-3">
              <div className="space-y-1">
                <label htmlFor="state" className="text-sm font-medium">
                  State
                </label>
                <Select id="state" name="state" defaultValue={state} className="w-56">
                  {STATES.map((value) => (
                    <option key={value || "all"} value={value}>
                      {value || "All states"}
                    </option>
                  ))}
                </Select>
              </div>
              <Button type="submit" variant="outline">
                Filter
              </Button>
            </form>
            {!result.ok ? (
              <ProblemAlert problem={result.problem} />
            ) : requests.length === 0 ? (
              <p className="text-sm text-muted-foreground" data-testid="requests-empty">
                No requests in this filter.
              </p>
            ) : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="data-table w-full min-w-[36rem] text-left">
                  <caption className="sr-only">Service requests for the signed-in tenant</caption>
                  <thead className="bg-muted">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-medium">
                        ID
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        State
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Summary
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Updated
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {requests.map((item) => (
                      <tr key={item.id} className="border-t border-border">
                        <td className="px-3 py-2">
                          <Link
                            className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            href={`/catalog/requests/${item.id}`}
                          >
                            {item.display_id}
                          </Link>
                        </td>
                        <td className="px-3 py-2">
                          <StatusBadge label={item.state} />
                        </td>
                        <td className="px-3 py-2">{item.summary}</td>
                        <td className="px-3 py-2 font-mono text-sm">
                          {item.updated_at ?? "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {nextCursor ? (
              <p className="text-sm">
                <Link
                  href={`/catalog/requests?cursor=${encodeURIComponent(nextCursor)}${state ? `&state=${encodeURIComponent(state)}` : ""}`}
                  className="underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  Next page
                </Link>
              </p>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
