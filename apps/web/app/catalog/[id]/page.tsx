import Link from "next/link";

import { CatalogRequestForm } from "@/app/catalog/request-form";
import { AppShell } from "@/components/app-shell";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { StatusBadge } from "@/components/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchMe, getOffering, getPublishedOfferingForm } from "@/lib/api";
import { fieldsFromPublishedDocument } from "@/lib/catalog-form";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

export default async function CatalogOfferingDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to view an offering"
        description="Offering detail uses GET /api/v1/catalog/offerings/{id}. Tenant comes from the token."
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
  const offeringResult = await getOffering(session.access_token, id);
  if (!offeringResult.ok) {
    return (
      <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
        <ProblemAlert
          problem={offeringResult.problem}
          fallback="Offering not found for this tenant."
        />
      </AppShell>
    );
  }

  const offering = offeringResult.data;
  const formResult = await getPublishedOfferingForm(session.access_token, offering.id);
  const published = formResult.ok ? formResult.data : null;
  const parsed = published ? fieldsFromPublishedDocument(published.document) : null;
  const canSubmit = offering.state === "published";

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <header className="rounded-lg border border-border bg-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="font-mono text-sm text-muted-foreground">{offering.display_id}</p>
              <h1 className="mt-1 text-2xl font-semibold">{offering.name}</h1>
            </div>
            <Link
              href="/catalog"
              className="text-sm text-muted-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Back to offerings
            </Link>
          </div>
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-muted-foreground">State</dt>
              <dd>
                <StatusBadge label={offering.state ?? "unknown"} />
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Approval</dt>
              <dd>{offering.requires_approval ? "required" : "not required"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">SLA target</dt>
              <dd>{offering.sla_target || "—"}</dd>
            </div>
          </dl>
          {offering.description ? (
            <p className="mt-4 text-sm text-muted-foreground">{offering.description}</p>
          ) : null}
        </header>

        <Card>
          <CardHeader>
            <CardTitle>Submit request</CardTitle>
            <CardDescription>
              POST /api/v1/requests with an Idempotency-Key. Only the published form revision is
              used. Tenant is not a form field.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {!formResult.ok ? <ProblemAlert problem={formResult.problem} /> : null}
            {published ? (
              <p className="text-sm text-muted-foreground">
                Published form revision {published.revision}.
              </p>
            ) : (
              <p className="text-sm text-muted-foreground">
                No published form revision. Summary-only submit is still allowed when the offering
                is published.
              </p>
            )}
            {parsed && !parsed.ok ? (
              <ProblemAlert problem={parsed.reason} />
            ) : null}
            {!canSubmit ? (
              <p className="text-sm text-muted-foreground">
                This offering is not published, so it cannot be requested.
              </p>
            ) : parsed && !parsed.ok ? (
              <p className="text-sm text-muted-foreground">
                The published form cannot be rendered because it is not a safe JSON Schema subset.
              </p>
            ) : (
              <CatalogRequestForm
                offeringId={offering.id}
                offeringName={offering.name}
                requiresEntitlement={Boolean(offering.requires_entitlement)}
                fields={parsed?.ok ? parsed.fields : []}
              />
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
