import Link from "next/link";

import { KnowledgeSearchForm } from "@/app/knowledge/knowledge-search";
import { AppShell } from "@/components/app-shell";
import { KnowledgeConfidenceChip } from "@/components/knowledge-confidence-list";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent } from "@/components/ui/card";
import {
  fetchMe,
  formatApiError,
  listKnowledgeArticles,
  searchKnowledge,
} from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";
import type { KnowledgeArticle, KnowledgeHit } from "@/lib/types";

export const dynamic = "force-dynamic";

function codes(value: string[] | undefined): string {
  return value?.length ? value.join(", ") : "—";
}

export default async function KnowledgePage({
  searchParams,
}: {
  searchParams: Promise<{ q?: string; platform?: string; cursor?: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to knowledge"
        description="Read-only published article search and list. Tenant comes from the verified token. This UI does not call the executions API."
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
  const platform = params.platform?.trim() ?? "";
  const cursor = params.cursor?.trim() || undefined;

  const listResult = query
    ? null
    : await listKnowledgeArticles(session.access_token, { cursor, size: 50 });
  const searchResult = query
    ? await searchKnowledge(session.access_token, query, {
        platform: platform || undefined,
      })
    : null;

  const articles: KnowledgeArticle[] = listResult?.ok ? listResult.data.data : [];
  const hits: KnowledgeHit[] = searchResult?.ok ? searchResult.data.data : [];
  const nextCursor = listResult?.ok ? listResult.data.next_cursor : null;

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Articles"
          description="Read-only published knowledge. Alpha seed includes 200 lab Windows articles (KB-WIN-0001–0200), 200 lab Linux articles (KB-LNX-0001–0200), 200 lab Kubernetes articles (KB-K8S-0001–0200), 200 lab Network articles (KB-NET-0001–0200), 200 lab Database articles (KB-DB-0001–0200), 200 lab iSeries articles (KB-ISE-0001–0200), 200 lab Middleware articles (KB-MDW-0001–0200), 200 lab Application articles (KB-APP-0001–0200), 200 lab Azure articles (KB-AZU-0001–0200), and 200 lab AWS articles (KB-AWS-0001–0200). Synthetic lab knowledge — not certified Microsoft or distro runbooks, not certified Kubernetes runbooks, and not certified vendor runbooks. Not Operational Intelligence error catalogs. IBM i is not certified. Publication is not execution authorization. This UI does not call the executions API."
        />
        <Card>
          <CardContent className="space-y-4 pt-5">
            <KnowledgeSearchForm query={query} platform={platform} />
            {listResult && !listResult.ok ? (
              <ProblemAlert problem={listResult.problem} />
            ) : searchResult && !searchResult.ok ? (
              <ProblemAlert problem={searchResult.problem} />
            ) : query ? (
              hits.length === 0 ? (
                <p className="text-sm text-muted-foreground" data-testid="knowledge-empty">
                  No published hits for this query.
                </p>
              ) : (
                <div className="overflow-x-auto rounded-md border border-border">
                  <table className="data-table w-full min-w-[36rem] text-left">
                    <caption className="sr-only">Published knowledge search hits</caption>
                    <thead className="bg-muted">
                      <tr>
                        <th scope="col" className="px-3 py-2 font-medium">
                          ID
                        </th>
                        <th scope="col" className="px-3 py-2 font-medium">
                          Title
                        </th>
                        <th scope="col" className="px-3 py-2 font-medium">
                          Platform
                        </th>
                        <th scope="col" className="px-3 py-2 font-medium">
                          Error codes
                        </th>
                        <th scope="col" className="px-3 py-2 font-medium">
                          Confidence
                        </th>
                      </tr>
                    </thead>
                    <tbody data-testid="knowledge-search-hits">
                      {hits.map((hit) => (
                        <tr key={hit.id} className="border-t border-border">
                          <td className="px-3 py-2">
                            <Link
                              className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                              href={`/knowledge/${hit.id}`}
                            >
                              {hit.display_id}
                            </Link>
                          </td>
                          <td className="px-3 py-2">{hit.title || "Untitled"}</td>
                          <td className="px-3 py-2">{hit.platform || "—"}</td>
                          <td className="px-3 py-2 font-mono text-xs">{codes(hit.error_codes)}</td>
                          <td className="px-3 py-2">
                            <KnowledgeConfidenceChip score={hit.score} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )
            ) : articles.length === 0 ? (
              <p className="text-sm text-muted-foreground" data-testid="knowledge-empty">
                No articles for this tenant.
              </p>
            ) : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="data-table w-full min-w-[36rem] text-left">
                  <caption className="sr-only">Knowledge articles for the signed-in tenant</caption>
                  <thead className="bg-muted">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-medium">
                        ID
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Title
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Platform
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        State
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Error codes
                      </th>
                    </tr>
                  </thead>
                  <tbody data-testid="knowledge-articles">
                    {articles.map((article) => (
                      <tr key={article.id} className="border-t border-border">
                        <td className="px-3 py-2">
                          <Link
                            className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            href={`/knowledge/${article.id}`}
                          >
                            {article.display_id}
                          </Link>
                        </td>
                        <td className="px-3 py-2">{article.title || "Untitled"}</td>
                        <td className="px-3 py-2">{article.platform || "—"}</td>
                        <td className="px-3 py-2">
                          <StatusBadge label={article.lifecycle} />
                        </td>
                        <td className="px-3 py-2 font-mono text-xs">{codes(article.error_codes)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {!query && nextCursor ? (
              <p className="text-sm">
                <Link
                  href={`/knowledge?cursor=${encodeURIComponent(nextCursor)}${
                    platform ? `&platform=${encodeURIComponent(platform)}` : ""
                  }`}
                  className="underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  Next page
                </Link>
              </p>
            ) : null}
            {listResult && !listResult.ok ? (
              <p className="text-xs text-muted-foreground">{formatApiError(listResult)}</p>
            ) : null}
            {searchResult && !searchResult.ok ? (
              <p className="text-xs text-muted-foreground">{formatApiError(searchResult)}</p>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
