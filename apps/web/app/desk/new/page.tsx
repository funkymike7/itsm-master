import { NewIncidentForm } from "@/app/desk/new-form";
import { AppShell } from "@/components/app-shell";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { SignInWall } from "@/components/sign-in-wall";
import { fetchMe } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

export default async function CreateIncidentPage() {
  const session = await readSession();
  if (!session) {
    return (
      <SignInWall
        title="Sign in to create an incident"
        description="Create uses POST /api/v1/incidents. Tenant is not a form field."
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
    <AppShell tenantName={tenantNameFromMe(me)} email={me.email} roles={me.roles} wide>
      <Card>
        <CardHeader>
          <CardTitle>Create incident</CardTitle>
          <CardDescription>
            POST /api/v1/incidents with an Idempotency-Key. Tenant is not a form field.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <NewIncidentForm />
        </CardContent>
      </Card>
    </AppShell>
  );
}
