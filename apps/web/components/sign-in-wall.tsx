import { AppShell } from "@/components/app-shell";
import { QueueMark } from "@/components/nav-icons";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export function SignInWall({
  title = "Sign in to the lab product UI",
  description = "This is the ITSM Master lab product UI. Sign in with Keycloak. Tenant comes from the verified token via GET /me, never from the URL or a form field.",
}: {
  title?: string;
  description?: string;
}) {
  return (
    <AppShell>
      <Card className="max-w-xl border-t-[3px] border-t-primary">
        <CardHeader>
          <QueueMark className="mb-2 size-9 text-primary" />
          <CardTitle>{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <p className="text-sm text-muted-foreground">
            This application is not Grafana, not Prometheus, and not an observability dashboard.
            Loopback GET /metrics stays API text.
          </p>
          <p className="text-sm text-muted-foreground">
            Service desk, NOC, catalog, knowledge, reporting, and admin require a lab session. This
            UI does not call the executions API.
          </p>
          <Button asChild>
            <a href="/api/auth/login">Sign in with Keycloak</a>
          </Button>
        </CardContent>
      </Card>
    </AppShell>
  );
}
