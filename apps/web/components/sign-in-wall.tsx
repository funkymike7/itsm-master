import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export function SignInWall({
  title = "Sign in",
  description = "Lab identity is Keycloak OIDC. Tenant comes from the verified token via GET /me, never from the request body.",
}: {
  title?: string;
  description?: string;
}) {
  return (
    <AppShell>
      <Card>
        <CardHeader>
          <CardTitle>{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <p className="text-sm text-muted-foreground">
            Service desk, NOC, catalog, and admin workspaces require a lab session.
          </p>
          <Button asChild>
            <a href="/api/auth/login">Sign in with Keycloak</a>
          </Button>
        </CardContent>
      </Card>
    </AppShell>
  );
}
