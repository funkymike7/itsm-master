import Link from "next/link";

import { BackLink } from "@/app/admin/admin-ui";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { loadAdminPage } from "@/lib/admin-context";
import { LAB_USER_LEGEND } from "@/lib/lab-users";
import { NAV_GROUPS } from "@/lib/nav-config";

export const dynamic = "force-dynamic";

const ADMIN_ITEMS = NAV_GROUPS.find((group) => group.id === "admin")?.items ?? [];

export default async function AdminOverviewPage() {
  const ctx = await loadAdminPage("Sign in to admin");
  if (!ctx.ok) {
    return ctx.node;
  }

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Admin"
          description="Tenants, connectors, policies, form revisions, and audit on the existing API. Hidden from anyone without tenant_admin. This UI does not call the executions API."
        />
        <Card>
          <CardHeader>
            <CardTitle>Current subject</CardTitle>
            <CardDescription>
              Identity stays in Keycloak. This page is not a user-admin console. Tenant comes from
              the verified token.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-muted-foreground">sub</dt>
                <dd className="font-mono" data-testid="admin-me-sub">
                  {ctx.me.sub}
                </dd>
              </div>
              <div>
                <dt className="text-muted-foreground">email</dt>
                <dd data-testid="admin-me-email">{ctx.me.email ?? "—"}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">tenant_id</dt>
                <dd className="font-mono">{ctx.me.tenant_id}</dd>
              </div>
              <div>
                <dt className="text-muted-foreground">roles</dt>
                <dd className="flex flex-wrap gap-1">
                  {ctx.me.roles.map((role) => (
                    <Badge key={role} variant="secondary">
                      {role}
                    </Badge>
                  ))}
                </dd>
              </div>
            </dl>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Lab user legend</CardTitle>
            <CardDescription>
              Seeded Keycloak users only. Do not load real customer records. Users and groups are
              not administered here.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto rounded-md border border-border">
              <table className="data-table w-full min-w-[28rem] text-left">
                <caption className="sr-only">Seeded lab users</caption>
                <thead className="bg-muted">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-medium">
                      Username
                    </th>
                    <th scope="col" className="px-3 py-2 font-medium">
                      Tenant
                    </th>
                    <th scope="col" className="px-3 py-2 font-medium">
                      Roles
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {LAB_USER_LEGEND.map((user) => (
                    <tr key={user.username} className="border-t border-border">
                      <td className="px-3 py-2 font-mono">{user.username}</td>
                      <td className="px-3 py-2">{user.tenant}</td>
                      <td className="px-3 py-2">{user.roles}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Admin destinations</CardTitle>
            <CardDescription>
              Nested links stay in the Admin group. Test-connection and diagnostics are not execute
              authorization. Live target create, package promote, SMTP, Grafana, and AI routing are
              out.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <ul className="grid gap-3 sm:grid-cols-2">
              {ADMIN_ITEMS.filter((item) => item.href !== "/admin").map((item) => (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    className="block rounded-md border border-border bg-primary-soft px-3 py-3 text-sm font-medium text-primary hover:border-primary hover:bg-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
            <p className="text-sm text-muted-foreground">
              Lab operators still cannot mint a third real customer tenant with production data.
              Form revisions stay a JSON Schema subset — no form JavaScript. Engineering workspace
              stays deferred.
            </p>
            <BackLink href="/" label="Back to home" />
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
