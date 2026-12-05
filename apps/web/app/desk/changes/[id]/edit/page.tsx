import Link from "next/link";

import { ChangeRecordForm } from "@/app/desk/changes/change-form";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { SignInWall } from "@/components/sign-in-wall";
import { Card, CardContent } from "@/components/ui/card";
import { fetchMe, getChange } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

export default async function EditChangePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to edit a change"
        description="Edit uses PATCH /api/v1/changes/{id} with If-Match. Tenant is not a form field."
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

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <PageHeader
          title={`Edit ${result.data.display_id}`}
          description="PATCH /api/v1/changes/{id} with If-Match. Change type stays as created. Tenant is not a form field."
          action={
            <Link
              href={`/desk/changes/${result.data.id}`}
              className="text-sm text-muted-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Back to detail
            </Link>
          }
        />
        <Card className="overflow-hidden">
          <header className="bg-primary px-5 py-2 text-primary-foreground">
            <h2 className="text-sm font-semibold">Edit change</h2>
          </header>
          <CardContent className="pt-5">
            <ChangeRecordForm mode="edit" record={result.data} />
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
