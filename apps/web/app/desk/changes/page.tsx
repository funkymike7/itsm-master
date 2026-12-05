import Link from "next/link";

import { ChangeQueueTable } from "@/app/desk/changes/queue-table";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { fetchMe, listChanges } from "@/lib/api";
import { CHANGE_STATES } from "@/lib/change-transitions";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";
import type { ChangeRecord } from "@/lib/types";

export const dynamic = "force-dynamic";

const STATES = ["", ...CHANGE_STATES];

export default async function ChangesQueuePage({
  searchParams,
}: {
  searchParams: Promise<{ state?: string; cursor?: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to changes"
        description="Change list, create, and detail use GET/POST /api/v1/changes. Tenant comes from the verified token."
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
  const result = await listChanges(session.access_token, {
    state: state || undefined,
    cursor,
  });
  const changes: ChangeRecord[] = result.ok ? result.data.data : [];
  const nextCursor = result.ok ? result.data.next_cursor : null;

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Changes"
          description="Standard, normal, and emergency records for this tenant. Urgency never bypasses authorization. This UI does not call the executions API."
          action={
            <Button asChild>
              <Link href="/desk/changes/new">Create change</Link>
            </Button>
          }
        />
        <Card className="overflow-hidden">
          <header className="bg-primary px-5 py-2 text-primary-foreground">
            <h2 className="text-sm font-semibold">Change queue</h2>
          </header>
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
            ) : (
              <ChangeQueueTable changes={changes} />
            )}
            {nextCursor ? (
              <p className="text-sm">
                <Link
                  href={`/desk/changes?cursor=${encodeURIComponent(nextCursor)}${state ? `&state=${encodeURIComponent(state)}` : ""}`}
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
