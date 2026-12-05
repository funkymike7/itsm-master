import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { fetchMe, fetchProbe } from "@/lib/api";
import { readSession } from "@/lib/cookies";
import { tenantNameFromMe } from "@/lib/tenants";

export const dynamic = "force-dynamic";

export default async function HealthPage() {
  const session = await readSession();
  let tenantName: string | null = null;
  let email: string | null = null;
  let roles: string[] = [];
  if (session) {
    try {
      const me = await fetchMe(session.access_token);
      if (me) {
        tenantName = tenantNameFromMe(me);
        email = me.email;
        roles = me.roles;
      }
    } catch {
      tenantName = null;
    }
  }

  const [health, ready] = await Promise.all([fetchProbe("/health"), fetchProbe("/ready")]);

  return (
    <AppShell tenantName={tenantName} email={email} roles={roles}>
      <div className="space-y-6">
        <PageHeader title="Health" description="Compose lab probes. This is not Grafana." />
        <Card>
          <CardContent className="space-y-4 pt-5" data-testid="health-status">
            <h2 className="text-base font-semibold">API status</h2>
            <ProbeRow name="GET /health" probe={health} />
            <ProbeRow name="GET /ready" probe={ready} />
            <p className="text-sm text-muted-foreground">
              Grafana / Loki / Prometheus processes stay off. Compose profile obs is not this page.
              Loopback GET /metrics stays API text.
            </p>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}

function ProbeRow({
  name,
  probe,
}: {
  name: string;
  probe: { ok: boolean; status: number; body: unknown };
}) {
  return (
    <div className="rounded-md border border-border p-4">
      <div className="flex items-center justify-between gap-3">
        <p className="font-medium">{name}</p>
        <Badge variant={probe.ok ? "secondary" : "outline"}>{probe.ok ? "ok" : "error"}</Badge>
      </div>
      <p className="mt-2 font-mono text-xs text-muted-foreground">HTTP {probe.status || "n/a"}</p>
      <pre className="mt-2 overflow-x-auto text-xs text-muted-foreground">
        {JSON.stringify(probe.body, null, 2)}
      </pre>
    </div>
  );
}
