import Link from "next/link";

import { QueueTable } from "@/app/desk/queue-table";
import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { Select } from "@/components/ui/input";
import { fetchMe, formatApiError, listIncidents, listSlaTimers } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import type { SlaTimer } from "@/lib/sla";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

const STATES = [
  "",
  "new",
  "classified",
  "assigned",
  "investigating",
  "resolution_proposed",
  "resolution_in_progress",
  "resolved",
  "closed",
  "pending_customer",
  "pending_vendor",
  "pending_change",
  "pending_approval",
  "cancelled",
];

export default async function DeskQueuePage({
  searchParams,
}: {
  searchParams: Promise<{ state?: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to the service desk"
        description="Incident queue and detail use the existing API. Tenant comes from the verified token."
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
  const [incidentsResult, timersResult] = await Promise.all([
    listIncidents(session.access_token, { state: state || undefined }),
    listSlaTimers(session.access_token),
  ]);

  const tenantName = tenantNameFromMe(me);
  const timers: SlaTimer[] = timersResult.ok ? timersResult.data.data : [];

  return (
    <AppShell tenantName={tenantName} email={me.email} roles={me.roles} wide>
      <Card>
        <CardHeader className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <CardTitle>Incident queue</CardTitle>
            <CardDescription>
              SLA text is joined from GET /sla/timers. Status is written as words, not color
              alone. This UI does not call the executions API.
            </CardDescription>
          </div>
          <Button asChild>
            <Link href="/desk/new">Create incident</Link>
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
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
          {!incidentsResult.ok ? (
            <ProblemAlert problem={incidentsResult.problem} />
          ) : (
            <QueueTable
              incidents={incidentsResult.data.data}
              timers={timers}
              tenantId={me.tenant_id}
              sub={me.sub}
            />
          )}
          {!timersResult.ok ? (
            <p className="text-xs text-muted-foreground">
              SLA timers unavailable: {formatApiError(timersResult)}. Queue still lists
              incidents with SLA Unknown.
            </p>
          ) : null}
        </CardContent>
      </Card>
    </AppShell>
  );
}
