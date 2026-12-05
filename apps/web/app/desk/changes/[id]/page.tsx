import Link from "next/link";

import { ChangeTransitionForm, LinkIncidentForm } from "@/app/desk/changes/detail-forms";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchMe, getChange } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

function formatList(values: string[] | undefined): string {
  return values?.length ? values.join(", ") : "—";
}

export default async function ChangeDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to view a change"
        description="Change detail uses GET /api/v1/changes/{id}. Tenant comes from the token."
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

  const { id } = await params;
  const result = await getChange(session.access_token, id);
  if (!result.ok) {
    return (
      <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
        <ProblemAlert problem={result.problem} fallback="Change not found for this tenant." />
      </AppShell>
    );
  }

  const item = result.data;
  const activities = item.activities ?? [];
  const linked = item.linked_incidents ?? [];

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6" data-testid="change-detail">
        <header className="overflow-hidden rounded-lg border border-border bg-card">
          <div className="bg-primary px-6 py-4 text-primary-foreground">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-mono text-sm text-primary-foreground/80">{item.display_id}</p>
                <h1 className="mt-1 text-2xl font-semibold">{item.summary}</h1>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <Button asChild variant="secondary" size="sm">
                  <Link href={`/desk/changes/${item.id}/edit`}>Edit change</Link>
                </Button>
                <Link
                  href="/desk/changes"
                  className="text-sm text-primary-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  Back to changes
                </Link>
              </div>
            </div>
          </div>
          <dl className="grid gap-3 px-6 py-4 text-sm sm:grid-cols-4">
            <div>
              <dt className="text-muted-foreground">State</dt>
              <dd>
                <StatusBadge label={item.state} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Type</dt>
              <dd>
                <StatusBadge label={item.change_type} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Risk / impact / urgency</dt>
              <dd className="flex flex-wrap gap-1">
                <StatusBadge label={item.risk ?? "unknown"} />
                <StatusBadge label={item.impact ?? "unknown"} />
                <StatusBadge label={item.urgency ?? "unknown"} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Authorization</dt>
              <dd>{item.authorization_kind || "not authorized"}</dd>
            </div>
          </dl>
        </header>

        <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(16rem,1fr)]">
          <Card className="overflow-hidden">
            <header className="bg-primary px-5 py-2 text-primary-foreground">
              <h2 className="text-sm font-semibold">Plan and window</h2>
            </header>
            <CardContent className="space-y-3 pt-5 text-sm">
              <p>{item.description || "No description."}</p>
              <p>Change model: {item.change_model || "—"}</p>
              <p>Service: {item.service_id || "—"}</p>
              <p>Affected services: {formatList(item.affected_services)}</p>
              <p>Affected CIs: {formatList(item.affected_cis)}</p>
              <p>
                Window: {item.window_start || "—"} → {item.window_end || "—"}
              </p>
              <p>Conflict check: {item.conflict_check_status || "not_run"}</p>
              <p>Implementation: {item.implementation_plan || "—"}</p>
              <p>Test: {item.test_plan || "—"}</p>
              <p>Recovery: {item.recovery_plan || "—"}</p>
              <p>Post-implementation review: {item.post_implementation_review || "—"}</p>
              <p className="text-xs text-muted-foreground">
                Authorized by {item.authorized_by || "—"}
                {item.authorized_at ? ` at ${item.authorized_at}` : ""}. Urgency never bypasses
                authorization.
              </p>
            </CardContent>
          </Card>

          <div className="space-y-6">
            <Card className="overflow-hidden">
              <header className="bg-primary px-5 py-2 text-primary-foreground">
                <h2 className="text-sm font-semibold">Transition</h2>
              </header>
              <CardContent className="pt-5">
                <ChangeTransitionForm
                  id={item.id}
                  state={item.state}
                  changeType={item.change_type}
                  changeModel={item.change_model}
                />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Link incident</CardTitle>
                <CardDescription>Same-tenant incident UUID only.</CardDescription>
              </CardHeader>
              <CardContent>
                <LinkIncidentForm id={item.id} />
              </CardContent>
            </Card>
          </div>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Activity</CardTitle>
            </CardHeader>
            <CardContent>
              {activities.length === 0 ? (
                <p className="text-sm text-muted-foreground">No activity yet.</p>
              ) : (
                <ol className="space-y-3 text-sm">
                  {activities.map((activity) => (
                    <li key={activity.id} className="rounded-md border border-border p-3">
                      <p className="font-medium">
                        {activity.kind} · {activity.visibility}
                      </p>
                      <p className="text-muted-foreground">{activity.body || "—"}</p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {activity.actor} · {activity.occurred_at}
                      </p>
                    </li>
                  ))}
                </ol>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Linked incidents</CardTitle>
            </CardHeader>
            <CardContent>
              {linked.length === 0 ? (
                <p className="text-sm text-muted-foreground">No incidents linked.</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {linked.map((incident) => (
                    <li key={incident.id}>
                      <Link
                        href={`/desk/${incident.id}`}
                        className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        {incident.display_id}
                      </Link>
                      <span className="text-muted-foreground"> · {incident.summary}</span>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
        <p className="text-xs text-muted-foreground" data-testid="no-execute">
          This screen does not call POST /executions. Grafana is not product UI.
        </p>
      </div>
    </AppShell>
  );
}
