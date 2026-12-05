import Link from "next/link";

import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { SignInWall } from "@/components/sign-in-wall";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchMe } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { visibleGroups } from "@/lib/nav-config";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const session = await readSession();
  if (!session) {
    return <SignInWall />;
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
      <SignInWall
        title="Session unusable"
        description={meError ?? "GET /me returned 401. Sign in again with Keycloak."}
      />
    );
  }

  const tenantName = tenantNameFromMe(me);
  const groups = visibleGroups(me.roles, true).filter((group) => group.id !== "utility");

  return (
    <AppShell tenantName={tenantName} email={me.email} roles={me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Home"
          description={`${tenantName}. Identity from GET /me. Not a metric wall.`}
        />
        <Card>
          <CardHeader>
            <CardTitle>Current tenant</CardTitle>
            <CardDescription>
              Sidebar shows only groups this role can use. Unused items are hidden, not disabled.
              Assets, releases, and improvements are later destinations, not extra groups in this
              slice.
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
            <div className="overflow-x-auto rounded-md border border-border">
              <table className="data-table w-full min-w-[28rem] text-left">
                <caption className="sr-only">Destinations visible to this role</caption>
                <thead>
                  <tr>
                    <th scope="col" className="font-medium">
                      Destination
                    </th>
                    <th scope="col" className="font-medium">
                      State in UI-001
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {groups.flatMap((group) =>
                    group.items.map((item) => (
                      <tr key={item.href} className="border-t border-border">
                        <td>
                          <Link
                            href={item.href}
                            className="underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                          >
                            {item.label}
                          </Link>
                        </td>
                        <td className="text-muted-foreground">
                          {item.href === "/desk" ||
                          item.href === "/noc" ||
                          item.href === "/catalog" ||
                          item.href === "/catalog/requests"
                            ? "live"
                            : "stub"}
                        </td>
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
