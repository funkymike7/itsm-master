import Link from "next/link";

import { ChangeRecordForm } from "@/app/desk/changes/change-form";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { SignInWall } from "@/components/sign-in-wall";
import { Card, CardContent } from "@/components/ui/card";
import { fetchMe } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

export default async function CreateChangePage() {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to create a change"
        description="Create uses POST /api/v1/changes. Tenant is not a form field."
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

  return (
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Create change"
          description="POST /api/v1/changes with an Idempotency-Key. Standard requires a documented change model. Tenant is not a form field."
          action={
            <Link
              href="/desk/changes"
              className="text-sm text-muted-foreground underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Back to changes
            </Link>
          }
        />
        <Card className="overflow-hidden">
          <header className="bg-primary px-5 py-2 text-primary-foreground">
            <h2 className="text-sm font-semibold">New change</h2>
          </header>
          <CardContent className="pt-5">
            <ChangeRecordForm mode="create" />
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
