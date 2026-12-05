import Link from "next/link";

import { CatalogKnowledgePanel } from "@/app/catalog/knowledge-panel";
import { CatalogKnowledgeSearch } from "@/app/catalog/knowledge-search";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  fetchMe,
  formatApiError,
  listOfferings,
  searchCatalogKnowledge,
} from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";
import type { Offering } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function CatalogOfferingsPage({
  searchParams,
}: {
  searchParams: Promise<{ q?: string; cursor?: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to the catalog"
        description="Published offerings and request forms use the existing API. Tenant comes from the verified token."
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
  const query = params.q?.trim() ?? "";
  const cursor = params.cursor?.trim() || undefined;
  const [offeringsResult, knowledgeResult] = await Promise.all([
    listOfferings(session.access_token, cursor),
    query ? searchCatalogKnowledge(session.access_token, query) : Promise.resolve(null),
  ]);
  const offerings: Offering[] = offeringsResult.ok ? offeringsResult.data.data : [];
  const nextCursor = offeringsResult.ok ? offeringsResult.data.next_cursor : null;

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Offerings"
          description="Browse published catalog offerings. Submit from an offering. This UI does not call the executions API."
        />
        <Card>
          <CardContent className="space-y-4 pt-5">
            {!offeringsResult.ok ? (
              <ProblemAlert problem={offeringsResult.problem} />
            ) : offerings.length === 0 ? (
              <p className="text-sm text-muted-foreground" data-testid="catalog-empty">
                No offerings for this tenant.
              </p>
            ) : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="data-table w-full min-w-[36rem] text-left">
                  <caption className="sr-only">Catalog offerings for the signed-in tenant</caption>
                  <thead className="bg-muted">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-medium">
                        ID
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Name
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        State
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Approval
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {offerings.map((offering) => (
                      <tr key={offering.id} className="border-t border-border">
                        <td className="px-3 py-2">
                          <Link
                            className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            href={`/catalog/${offering.id}`}
                          >
                            {offering.display_id}
                          </Link>
                        </td>
                        <td className="px-3 py-2">{offering.name}</td>
                        <td className="px-3 py-2">
                          <StatusBadge label={offering.state ?? "unknown"} />
                        </td>
                        <td className="px-3 py-2 text-sm">
                          {offering.requires_approval ? "required" : "not required"}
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
                  href={`/catalog?cursor=${encodeURIComponent(nextCursor)}${query ? `&q=${encodeURIComponent(query)}` : ""}`}
                  className="underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  Next page
                </Link>
              </p>
            ) : null}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Knowledge search</CardTitle>
            <CardDescription>
              Published articles only. Suggestions are not authorization. Investigation traces,
              package diffs, and execution logs are not shown here.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <CatalogKnowledgeSearch query={query} />
            {!query ? (
              <p className="text-sm text-muted-foreground">Enter a query to search.</p>
            ) : knowledgeResult && !knowledgeResult.ok ? (
              <ProblemAlert problem={knowledgeResult.problem} />
            ) : knowledgeResult?.ok ? (
              <CatalogKnowledgePanel hits={knowledgeResult.data.data} />
            ) : null}
          </CardContent>
        </Card>
        {offeringsResult.ok ? null : (
          <p className="text-xs text-muted-foreground">{formatApiError(offeringsResult)}</p>
        )}
      </div>
    </AppShell>
  );
}
