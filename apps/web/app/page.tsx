import { AppShell } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchMe } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const session = await readSession();
  if (!session) {
    return (
      <AppShell>
        <Card>
          <CardHeader>
            <CardTitle>Sign in</CardTitle>
            <CardDescription>
              Lab identity is Keycloak OIDC. Tenant comes from the verified token via GET
              /me, never from the request body.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <p className="text-sm text-muted-foreground">
              Service desk is available after sign-in. Tenant still comes from GET /me.
            </p>
            <Button asChild>
              <a href="/api/auth/login">Sign in with Keycloak</a>
            </Button>
          </CardContent>
        </Card>
      </AppShell>
    );
  }

  let meError: string | null = null;
  let me = null;
  try {
    me = await fetchMe(session.access_token);
  } catch (error) {
    meError = error instanceof Error ? error.message : "GET /me failed";
  }

  if (!me) {
    return (
      <AppShell>
        <Card>
          <CardHeader>
            <CardTitle>Session unusable</CardTitle>
            <CardDescription>
              {meError ?? "GET /me returned 401. Sign in again with Keycloak."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild>
              <a href="/api/auth/login">Sign in with Keycloak</a>
            </Button>
          </CardContent>
        </Card>
      </AppShell>
    );
  }

  const tenantName = tenantNameFromMe(me);

  return (
    <AppShell tenantName={tenantName} email={me.email} roles={me.roles}>
      <Card>
        <CardHeader>
          <CardTitle>Current tenant</CardTitle>
          <CardDescription>
            Identity from GET /api/v1/me. Display name is the lab fixture for that tenant_id.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div>
            <p className="text-sm text-muted-foreground">Tenant name</p>
            <p className="text-2xl font-semibold" data-testid="tenant-name">
              {tenantName}
            </p>
          </div>
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-muted-foreground">tenant_id</dt>
              <dd className="font-mono" data-testid="tenant-id">
                {me.tenant_id}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">sub</dt>
              <dd className="font-mono" data-testid="me-sub">
                {me.sub}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">email</dt>
              <dd data-testid="me-email">{me.email ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">roles</dt>
              <dd className="flex flex-wrap gap-1" data-testid="me-roles">
                {me.roles.length
                  ? me.roles.map((role) => (
                      <Badge key={role} variant="secondary">
                        {role}
                      </Badge>
                    ))
                  : "—"}
              </dd>
            </div>
          </dl>
          <Button asChild>
            <a href="/desk">Open service desk</a>
          </Button>
        </CardContent>
      </Card>
    </AppShell>
  );
}
