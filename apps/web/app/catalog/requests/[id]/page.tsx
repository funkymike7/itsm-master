import Link from "next/link";

import { RequestTransitionForm } from "@/app/catalog/transition-form";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchMe, getOffering, getRequest } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

export default async function CatalogRequestDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to view a request"
        description="Request detail uses GET /api/v1/requests/{id}. Tenant comes from the token."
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
  const requestResult = await getRequest(session.access_token, id);
  if (!requestResult.ok) {
    return (
      <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
        <ProblemAlert
          problem={requestResult.problem}
          fallback="Request not found for this tenant."
        />
      </AppShell>
    );
  }

  const item = requestResult.data;
  const offeringResult = item.offering_id
    ? await getOffering(session.access_token, item.offering_id)
    : null;
  const offering = offeringResult?.ok ? offeringResult.data : null;
  const workOrders = item.work_orders ?? [];
  const formValues = item.form_values ?? {};

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <header className="rounded-lg border border-border bg-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-mono text-sm text-muted-foreground">{item.display_id}</p>
              <h1 className="mt-1 text-2xl font-semibold">{item.summary}</h1>
            </div>
            <Link
              href="/catalog/requests"
              className="text-sm text-muted-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Back to requests
            </Link>
          </div>
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-muted-foreground">State</dt>
              <dd>
                <StatusBadge label={item.state} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Offering</dt>
              <dd>
                {offering ? (
                  <Link
                    href={`/catalog/${offering.id}`}
                    className="underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {offering.display_id} {offering.name}
                  </Link>
                ) : (
                  item.offering_id ?? "—"
                )}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Requester</dt>
              <dd className="font-mono">{item.requester || "—"}</dd>
            </div>
          </dl>
        </header>

        <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(16rem,1fr)]">
          <Card>
            <CardHeader>
              <CardTitle>Submitted values</CardTitle>
              <CardDescription>
                Values validated against the published form revision when one exists.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {Object.keys(formValues).length === 0 ? (
                <p className="text-sm text-muted-foreground">No form values recorded.</p>
              ) : (
                <dl className="space-y-2 text-sm">
                  {Object.entries(formValues).map(([key, value]) => (
                    <div key={key}>
                      <dt className="text-muted-foreground">{key}</dt>
                      <dd className="font-mono">{formatFormValue(value)}</dd>
                    </div>
                  ))}
                </dl>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Transition</CardTitle>
            </CardHeader>
            <CardContent>
              <RequestTransitionForm
                id={item.id}
                state={item.state}
                requiresApproval={Boolean(offering?.requires_approval)}
              />
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Work orders</CardTitle>
            <CardDescription>
              Linked from this request when the API returns them. There is no separate work-order
              console in this slice.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {workOrders.length === 0 ? (
              <p className="text-sm text-muted-foreground">No work orders on this request.</p>
            ) : (
              <ul className="space-y-2">
                {workOrders.map((order) => (
                  <li key={order.id} id={`wo-${order.id}`} className="rounded-md border border-border px-3 py-2">
                    <p className="font-mono text-sm">
                      <a
                        href={`#wo-${order.id}`}
                        className="underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        {order.display_id}
                      </a>
                    </p>
                    <p className="text-sm">{order.summary}</p>
                    <StatusBadge label={order.state} />
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}

function formatFormValue(value: unknown): string {
  if (value == null) {
    return "—";
  }
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return JSON.stringify(value);
}
