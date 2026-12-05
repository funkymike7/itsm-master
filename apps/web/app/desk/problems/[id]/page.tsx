import Link from "next/link";

import {
  EditProblemForm,
  LinkIncidentForm,
  ProblemTransitionForm,
} from "@/app/desk/problems/detail-forms";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { StatusBadge } from "@/components/status-badge";
import { fetchMe, getProblem } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { listToLines } from "@/lib/problem-states";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

export default async function ProblemDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to view a problem"
        description="Problem detail uses GET /api/v1/problems/{id}. Tenant comes from the token."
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
  const result = await getProblem(session.access_token, id);

  if (!result.ok) {
    return (
      <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
        <ProblemAlert problem={result.problem} fallback="Problem not found for this tenant." />
      </AppShell>
    );
  }

  const problem = result.data;
  const activities = problem.activities ?? [];
  const linkedIncidents = problem.linked_incidents ?? [];

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6" data-testid="no-execute">
        <header className="overflow-hidden rounded-lg border border-border bg-card">
          <div className="flex flex-wrap items-start justify-between gap-3 bg-primary px-4 py-3 text-primary-foreground">
            <div>
              <p className="font-mono text-sm text-primary-foreground/80">{problem.display_id}</p>
              <h1 className="mt-1 text-xl font-semibold">{problem.summary}</h1>
            </div>
            <Link
              href="/desk/problems"
              className="text-sm text-primary-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-foreground"
            >
              Back to queue
            </Link>
          </div>
          <dl className="grid gap-3 px-4 py-4 text-sm sm:grid-cols-4">
            <div>
              <dt className="text-muted-foreground">State</dt>
              <dd>
                <StatusBadge label={problem.state} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Source</dt>
              <dd>
                <StatusBadge label={problem.source ?? "user"} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Recurrence</dt>
              <dd className="font-mono">{problem.recurrence_count}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Updated</dt>
              <dd className="font-mono text-xs">{problem.updated_at ?? "—"}</dd>
            </div>
          </dl>
        </header>

        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,18rem)]">
          <article className="overflow-hidden rounded-lg border border-border bg-card">
            <header className="bg-primary px-4 py-2 text-primary-foreground">
              <h2 className="text-sm font-semibold">Edit problem</h2>
              <p className="text-xs text-primary-foreground/80">
                PATCH /api/v1/problems/{"{id}"} with If-Match. Tenant is not a form field.
              </p>
            </header>
            <div className="space-y-4 p-5 text-sm">
              <p className="text-muted-foreground">
                Workaround: {problem.workaround || "None recorded."} Confirmed cause:{" "}
                {problem.confirmed_cause || "Not confirmed."}
              </p>
              <p className="text-muted-foreground">
                Evidence: {listToLines(problem.evidence) || "—"}. Hypotheses:{" "}
                {listToLines(problem.hypotheses) || "—"}.
              </p>
              <EditProblemForm problem={problem} />
            </div>
          </article>

          <div className="space-y-6">
            <article className="overflow-hidden rounded-lg border border-border bg-card">
              <header className="bg-primary px-4 py-2 text-primary-foreground">
                <h2 className="text-sm font-semibold">Transitions</h2>
              </header>
              <div className="p-5">
                <ProblemTransitionForm
                  id={problem.id}
                  state={problem.state}
                  confirmedCause={problem.confirmed_cause}
                />
              </div>
            </article>
            <article className="overflow-hidden rounded-lg border border-border bg-card">
              <header className="bg-primary px-4 py-2 text-primary-foreground">
                <h2 className="text-sm font-semibold">Linked incidents</h2>
              </header>
              <div className="space-y-4 p-5 text-sm">
                {linkedIncidents.length === 0 ? (
                  <p className="text-muted-foreground">No linked incidents.</p>
                ) : (
                  <ul className="space-y-2">
                    {linkedIncidents.map((incident) => (
                      <li key={incident.id}>
                        <Link
                          className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                          href={`/desk/${incident.id}`}
                        >
                          {incident.display_id}
                        </Link>
                        <span className="text-muted-foreground"> · {incident.state}</span>
                        <p>{incident.summary}</p>
                      </li>
                    ))}
                  </ul>
                )}
                <LinkIncidentForm id={problem.id} />
              </div>
            </article>
          </div>
        </div>

        <article className="overflow-hidden rounded-lg border border-border bg-card">
          <header className="bg-primary px-4 py-2 text-primary-foreground">
            <h2 className="text-sm font-semibold">Activity</h2>
          </header>
          <ol className="space-y-3 p-5 text-sm">
            {activities.length === 0 ? (
              <li className="text-muted-foreground">No activity yet.</li>
            ) : (
              activities.map((item) => (
                <li key={item.id} className="rounded-md border border-border p-3">
                  <p className="font-medium">
                    {item.kind} · {item.visibility}
                  </p>
                  <p className="text-muted-foreground">{item.body || "—"}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {item.actor} · {item.occurred_at}
                  </p>
                </li>
              ))
            )}
          </ol>
        </article>
      </div>
    </AppShell>
  );
}
