import { NextPageLink } from "@/app/admin/admin-ui";
import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { listAuditEvents } from "@/lib/api";
import { loadAdminPage } from "@/lib/admin-context";
import type { AuditEvent } from "@/lib/types";

export const dynamic = "force-dynamic";

function matchesFilter(event: AuditEvent, action: string, actor: string): boolean {
  if (action && !event.action.toLowerCase().includes(action.toLowerCase())) {
    return false;
  }
  if (actor && !event.actor.toLowerCase().includes(actor.toLowerCase())) {
    return false;
  }
  return true;
}

export default async function AdminAuditPage({
  searchParams,
}: {
  searchParams: Promise<{ cursor?: string; action?: string; actor?: string }>;
}) {
  const ctx = await loadAdminPage("Sign in to admin");
  if (!ctx.ok) {
    return ctx.node;
  }
  const params = await searchParams;
  const cursor = params.cursor?.trim() || undefined;
  const action = params.action?.trim() ?? "";
  const actor = params.actor?.trim() ?? "";
  const result = await listAuditEvents(ctx.token, cursor);
  const events: AuditEvent[] = result.ok ? result.data.data : [];
  const nextCursor = result.ok ? result.data.next_cursor : null;
  const visible = events.filter((event) => matchesFilter(event, action, actor));

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="Audit"
          description="GET /api/v1/audit/events for this tenant. Cursor pagination is the API filter. Action and actor filters apply to the current page only."
        />
        <Card>
          <CardContent className="space-y-4 pt-5">
            <form method="get" className="flex flex-wrap items-end gap-3">
              <div className="space-y-1">
                <label htmlFor="audit-action" className="text-sm font-medium">
                  Action contains
                </label>
                <Input id="audit-action" name="action" defaultValue={action} className="w-48" />
              </div>
              <div className="space-y-1">
                <label htmlFor="audit-actor" className="text-sm font-medium">
                  Actor contains
                </label>
                <Input id="audit-actor" name="actor" defaultValue={actor} className="w-48" />
              </div>
              <Button type="submit" variant="outline">
                Filter page
              </Button>
            </form>
            {!result.ok ? (
              <ProblemAlert problem={result.problem} />
            ) : visible.length === 0 ? (
              <p className="text-sm text-muted-foreground">No audit events on this page.</p>
            ) : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="data-table w-full min-w-[48rem] text-left">
                  <caption className="sr-only">Audit events for the signed-in tenant</caption>
                  <thead className="bg-muted">
                    <tr>
                      <th scope="col" className="px-3 py-2 font-medium">
                        When
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Actor
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Action
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Resource
                      </th>
                      <th scope="col" className="px-3 py-2 font-medium">
                        Summary
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {visible.map((event) => (
                      <tr key={event.id} className="border-t border-border">
                        <td className="px-3 py-2 font-mono text-xs">{event.occurred_at}</td>
                        <td className="px-3 py-2 font-mono text-xs">{event.actor}</td>
                        <td className="px-3 py-2">{event.action}</td>
                        <td className="px-3 py-2 font-mono text-xs">
                          {event.resource_type}
                          {event.resource_id ? ` ${event.resource_id}` : ""}
                        </td>
                        <td className="px-3 py-2 text-sm">{event.summary ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <NextPageLink
              href={`/admin/audit${action || actor ? `?action=${encodeURIComponent(action)}&actor=${encodeURIComponent(actor)}` : ""}`}
              cursor={nextCursor}
            />
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
