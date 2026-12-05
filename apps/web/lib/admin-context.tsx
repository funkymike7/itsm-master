import type { ReactNode } from "react";

import { AppShell } from "@/components/app-shell";
import { SignInWall } from "@/components/sign-in-wall";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchMe } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { canSeeAdmin } from "@/lib/roles";
import { tenantNameFromMe, type Me } from "@/lib/tenants";

export function AdminDenied() {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Admin is limited to tenant_admin</CardTitle>
        <CardDescription>
          The Admin group is hidden unless GET /me.roles includes tenant_admin. Guessing this URL
          does not grant access. Identity stays in Keycloak. This UI does not call the executions
          API.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <p className="text-sm text-muted-foreground">
          Tenant still comes from the verified token. This is not Grafana.
        </p>
      </CardContent>
    </Card>
  );
}

export type AdminContext =
  | { ok: false; node: ReactNode }
  | { ok: true; token: string; me: Me; tenantName: string };

export async function loadAdminPage(wallTitle: string): Promise<AdminContext> {
  const session = await readSession();
  if (!session) {
    return {
      ok: false,
      node: (
        <SignInWall
          title={wallTitle}
          description="Admin uses the existing API. Tenant comes from the verified token via GET /me, never from the URL or a form field."
        />
      ),
    };
  }
  let me;
  try {
    me = await fetchMe(session.access_token);
  } catch {
    me = null;
  }
  if (!me) {
    return {
      ok: false,
      node: (
        <SignInWall title="Session unusable" description="GET /me returned 401. Sign in again." />
      ),
    };
  }
  const tenantName = tenantNameFromMe(me);
  if (!canSeeAdmin(me.roles)) {
    return {
      ok: false,
      node: (
        <AppShell tenantName={tenantName} email={me.email} roles={me.roles}>
          <AdminDenied />
        </AppShell>
      ),
    };
  }
  return { ok: true, token: session.access_token, me, tenantName };
}
