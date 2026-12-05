import Link from "next/link";

import { AssignForm, MajorForms, TransitionForm } from "@/app/desk/detail-forms";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { SignInWall } from "@/components/sign-in-wall";
import {
  fetchMe,
  formatApiError,
  getIncident,
  getMajorIncident,
  getMajorTimeline,
  listIntelligenceRemediations,
  listInvestigations,
  listSlaTimers,
  searchKnowledge,
} from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { slaForIncident } from "@/lib/sla";
import { tenantNameFromMe } from "@/lib/tenants";
import { cn } from "@/lib/utils";

export const dynamic = "force-dynamic";

const TABS = [
  { id: "activity", label: "Activity" },
  { id: "related", label: "Related" },
  { id: "remediation", label: "Remediation" },
  { id: "audit", label: "Audit" },
] as const;

export default async function IncidentDetailPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ tab?: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to view an incident"
        description="Incident detail uses GET /api/v1/incidents/{id}. Tenant comes from the token."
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
  const { tab: rawTab } = await searchParams;
  const tab = TABS.some((item) => item.id === rawTab) ? rawTab : "activity";

  const incidentResult = await getIncident(session.access_token, id);
  const [timersResult, knowledgeResult, investigationsResult, majorResult, timelineResult, remediationsResult] =
    incidentResult.ok
      ? await Promise.all([
          listSlaTimers(session.access_token),
          searchKnowledge(session.access_token, incidentResult.data.summary),
          listInvestigations(session.access_token, id),
          getMajorIncident(session.access_token, id),
          getMajorTimeline(session.access_token, id),
          listIntelligenceRemediations(session.access_token),
        ])
      : [
          { ok: false as const, status: 0, problem: { title: "skipped" } },
          { ok: false as const, status: 0, problem: { title: "skipped" } },
          { ok: false as const, status: 0, problem: { title: "skipped" } },
          { ok: false as const, status: 0, problem: { title: "skipped" } },
          { ok: false as const, status: 0, problem: { title: "skipped" } },
          { ok: false as const, status: 0, problem: { title: "skipped" } },
        ];

  if (!incidentResult.ok) {
    return (
      <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
        <ProblemAlert problem={incidentResult.problem} fallback="Incident not found for this tenant." />
      </AppShell>
    );
  }

  const incident = incidentResult.data;
  const sla = slaForIncident(incident.id, timersResult.ok ? timersResult.data.data : []);
  const major = majorResult.ok ? majorResult.data : null;
  const knowledge = knowledgeResult.ok ? knowledgeResult.data.data : [];
  const investigations = investigationsResult.ok ? investigationsResult.data.data : [];
  const majorTimeline = timelineResult.ok ? timelineResult.data.data : [];
  const remediations = remediationsResult.ok ? remediationsResult.data.data : [];
  const activities = incident.activities ?? [];

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <header className="rounded-lg border border-border bg-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-mono text-sm text-muted-foreground">{incident.display_id}</p>
              <h1 className="mt-1 text-2xl font-semibold">{incident.summary}</h1>
            </div>
            <Link
              href="/desk"
              className="text-sm text-muted-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Back to queue
            </Link>
          </div>
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-4">
            <div>
              <dt className="text-muted-foreground">State</dt>
              <dd>
                <StatusBadge label={incident.state} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Priority</dt>
              <dd>
                <StatusBadge label={incident.priority} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">SLA</dt>
              <dd>{sla.label}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Major overlay</dt>
              <dd>
                <StatusBadge label={major?.status ?? "none"} />
              </dd>
            </div>
          </dl>
        </header>

        <div className="grid gap-6 lg:grid-cols-[minmax(0,18rem)_minmax(0,1fr)_minmax(0,18rem)]">
          <Card>
            <CardHeader>
              <CardTitle>Summary</CardTitle>
              <CardDescription>Assignment uses PATCH with If-Match.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              <p>{incident.description || "No description."}</p>
              <p>
                Impact <StatusBadge label={incident.impact ?? "unknown"} /> Urgency{" "}
                <StatusBadge label={incident.urgency ?? "unknown"} />
              </p>
              <p>Service: {incident.service_id || "—"}</p>
              <p>CI: {incident.configuration_item_id || "—"}</p>
              <AssignForm
                id={incident.id}
                recordVersion={incident.record_version}
                assignee={incident.assignee}
                assignmentGroup={incident.assignment_group}
              />
              <TransitionForm
                id={incident.id}
                state={incident.state}
                recordVersion={incident.record_version}
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Activity</CardTitle>
              <CardDescription>Record timeline and major-coordination events.</CardDescription>
            </CardHeader>
            <CardContent>
              <nav aria-label="Incident sections" className="mb-4 flex flex-wrap gap-2">
                {TABS.map((item) => (
                  <Link
                    key={item.id}
                    href={`/desk/${incident.id}?tab=${item.id}`}
                    className={cn(
                      "rounded-md border px-3 py-1 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      tab === item.id
                        ? "border-primary bg-primary text-primary-foreground"
                        : "border-border text-muted-foreground",
                    )}
                    aria-current={tab === item.id ? "page" : undefined}
                  >
                    {item.label}
                  </Link>
                ))}
              </nav>
              {tab === "activity" ? (
                <ol className="space-y-3 text-sm">
                  {activities.length === 0 && majorTimeline.length === 0 ? (
                    <li className="text-muted-foreground">No activity yet.</li>
                  ) : null}
                  {activities.map((item) => (
                    <li key={item.id} className="rounded-md border border-border p-3">
                      <p className="font-medium">
                        {item.kind} · {item.visibility}
                      </p>
                      <p className="text-muted-foreground">{item.body || "—"}</p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {item.actor} · {item.occurred_at}
                      </p>
                    </li>
                  ))}
                  {majorTimeline.map((item) => (
                    <li key={item.id} className="rounded-md border border-border p-3">
                      <p className="font-medium">major:{item.kind}</p>
                      <p>{item.summary}</p>
                    </li>
                  ))}
                </ol>
              ) : null}
              {tab === "related" ? (
                <div className="space-y-3 text-sm">
                  <p>Related events: {incident.related_events?.length ?? 0}</p>
                  <p>Related knowledge ids: {incident.related_knowledge?.length ?? 0}</p>
                  <p className="text-muted-foreground">
                    Full problem and change queues are out of this task. Links already on the
                    incident record are listed above.
                  </p>
                </div>
              ) : null}
              {tab === "remediation" ? (
                <div className="space-y-3 text-sm" data-testid="no-execute">
                  <p className="text-muted-foreground">
                    Remediation execute is not available from this UI. POST /executions stays the
                    lab mock API (R0/R1). AUTO_REMEDIATION is triage metadata. This screen will
                    not send a live host and will not auto-clear child events.
                  </p>
                  {remediations.length === 0 ? (
                    <p className="text-muted-foreground">No mocked suggestions for this tenant.</p>
                  ) : (
                    <ul className="space-y-2">
                      {remediations.map((item) => (
                        <li key={item.id}>
                          <p className="font-mono">
                            {item.display_id} · {item.status}
                          </p>
                          <p className="text-muted-foreground">
                            AUTO_REMEDIATION {item.auto_remediation || "none"}
                            {item.approval_id ? " · approval bound" : " · approval absent"}
                          </p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ) : null}
              {tab === "audit" ? (
                <p className="text-sm text-muted-foreground">
                  Append-only audit is GET /audit/events (admin later). This detail shows the
                  incident activity list on the Activity tab.
                </p>
              ) : null}
            </CardContent>
          </Card>

          <div className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle>Knowledge and AI</CardTitle>
                <CardDescription>
                  Suggestions from knowledge search and investigations. Not authorization.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 text-sm">
                {!knowledgeResult.ok ? (
                  <ProblemAlert problem={knowledgeResult.problem} />
                ) : knowledge.length === 0 ? (
                  <p className="text-muted-foreground">No knowledge hits for this summary.</p>
                ) : (
                  <ul className="space-y-2">
                    {knowledge.map((hit) => (
                      <li key={hit.id}>
                        <p className="font-mono">{hit.display_id}</p>
                        <p>{hit.title || "Untitled"}</p>
                        <p className="text-xs text-muted-foreground">score {hit.score}</p>
                      </li>
                    ))}
                  </ul>
                )}
                <div>
                  <p className="font-medium">Investigations</p>
                  {investigations.length === 0 ? (
                    <p className="text-muted-foreground">None queued.</p>
                  ) : (
                    <ul className="mt-2 space-y-2">
                      {investigations.map((item) => (
                        <li key={item.id}>
                          {item.display_id} · {item.state}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Major overlay</CardTitle>
              </CardHeader>
              <CardContent>
                <MajorForms id={incident.id} overlayStatus={major?.status ?? null} />
              </CardContent>
            </Card>
          </div>
        </div>
        {!timersResult.ok ? (
          <p className="text-xs text-muted-foreground">
            SLA timers unavailable: {formatApiError(timersResult)}.
          </p>
        ) : null}
      </div>
    </AppShell>
  );
}
