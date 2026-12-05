import Link from "next/link";

import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { fetchMe, listProblems } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { PROBLEM_STATES } from "@/lib/problem-states";
import { tenantNameFromMe } from "@/lib/tenants";
import type { ProblemRecord } from "@/lib/types";

export const dynamic = "force-dynamic";

const STATES = ["", ...PROBLEM_STATES];

export default async function ProblemsQueuePage({
  searchParams,
}: {
  searchParams: Promise<{ state?: string; cursor?: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to problems"
        description="Problem list and forms use GET /api/v1/problems. Tenant comes from the verified token."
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
      <SignInWall
        title="Session unusable"
        description="GET /me returned 401. Sign in again with Keycloak."
      />
    );
  }

  const params = await searchParams;
  const state = params.state?.trim() ?? "";
  const cursor = params.cursor?.trim() || undefined;
  const result = await listProblems(session.access_token, {
    state: state || undefined,
    cursor,
  });
  const problems: ProblemRecord[] = result.ok ? result.data.data : [];
  const nextCursor = result.ok ? result.data.next_cursor : null;

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Problems"
          description="Reduce recurrence with known errors and workarounds. This UI does not call the executions API."
          action={
            <Button asChild>
              <Link href="/desk/problems/new">Create problem</Link>
            </Button>
          }
        />
        <article className="overflow-hidden rounded-lg border border-border bg-card">
          <header className="bg-primary px-4 py-2 text-primary-foreground">
            <h2 className="text-sm font-semibold">Problem queue</h2>
          </header>
          <Card className="border-0">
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
                <ProblemAlert problem={result.problem} fallback="Problem list failed for this tenant." />
              ) : problems.length === 0 ? (
                <p className="text-sm text-muted-foreground" data-testid="problems-empty">
                  No problems in this filter.
                </p>
              ) : (
                <div className="overflow-x-auto rounded-md border border-border">
                  <table className="data-table w-full min-w-[40rem] text-left" data-testid="problems-table">
                    <caption className="sr-only">Problem queue for the signed-in tenant</caption>
                    <thead className="bg-primary text-primary-foreground">
                      <tr>
                        <th scope="col" className="px-3 py-2 font-medium">
                          ID
                        </th>
                        <th scope="col" className="px-3 py-2 font-medium">
                          State
                        </th>
                        <th scope="col" className="px-3 py-2 font-medium">
                          Recurrence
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
                      {problems.map((problem) => (
                        <tr key={problem.id} className="border-t border-border">
                          <td className="px-3 py-2">
                            <Link
                              className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                              href={`/desk/problems/${problem.id}`}
                            >
                              {problem.display_id}
                            </Link>
                          </td>
                          <td className="px-3 py-2">
                            <StatusBadge label={problem.state} />
                          </td>
                          <td className="px-3 py-2 font-mono">{problem.recurrence_count}</td>
                          <td className="px-3 py-2">{problem.summary}</td>
                          <td className="px-3 py-2 font-mono text-sm">
                            {problem.updated_at ?? "—"}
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
                    href={`/desk/problems?cursor=${encodeURIComponent(nextCursor)}${state ? `&state=${encodeURIComponent(state)}` : ""}`}
                    className="underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    Next page
                  </Link>
                </p>
              ) : null}
            </CardContent>
          </Card>
        </article>
      </div>
    </AppShell>
  );
}
