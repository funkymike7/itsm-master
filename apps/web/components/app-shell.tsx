import Link from "next/link";

import { AppSidebar } from "@/components/app-sidebar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

type AppShellProps = {
  tenantName?: string | null;
  email?: string | null;
  roles?: string[];
  children: React.ReactNode;
};

const focusRing =
  "rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2";

export function AppShell({
  tenantName,
  email,
  roles = [],
  children,
}: AppShellProps) {
  const signedIn = Boolean(tenantName);

  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground focus:ring-2 focus:ring-ring"
      >
        Skip to content
      </a>
      <header className="flex h-14 items-center gap-3 border-b border-border bg-card px-4">
        <Link href="/" className={`text-sm font-semibold tracking-tight ${focusRing}`}>
          ITSM Master
        </Link>
        <Badge variant="secondary">Lab</Badge>
        {tenantName ? (
          <Badge variant="outline" data-testid="header-tenant-name">
            {tenantName}
          </Badge>
        ) : null}
        <div className="ml-auto flex items-center gap-3">
          {signedIn ? (
            <>
              {email ? (
                <span className="hidden text-muted-foreground sm:inline" data-testid="header-email">
                  {email}
                </span>
              ) : null}
              <Button asChild variant="ghost" size="sm">
                <a href="/api/auth/logout">Sign out</a>
              </Button>
            </>
          ) : (
            <nav className="flex items-center gap-3 text-sm" aria-label="Utility">
              <Link className={`text-muted-foreground hover:text-foreground ${focusRing}`} href="/health">
                Health
              </Link>
              <Button asChild size="sm">
                <a href="/api/auth/login">Sign in</a>
              </Button>
            </nav>
          )}
        </div>
      </header>
      {signedIn ? (
        <div className="flex min-h-0 flex-1">
          <aside className="hidden w-[15.5rem] shrink-0 border-r border-border bg-sidebar md:block">
            <AppSidebar roles={roles} />
          </aside>
          <div className="flex min-w-0 flex-1 flex-col">
            <details className="border-b border-border bg-sidebar px-4 py-2 md:hidden">
              <summary className={`cursor-pointer text-sm font-medium ${focusRing}`}>Menu</summary>
              <AppSidebar roles={roles} />
            </details>
            <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-6 py-6" tabIndex={-1}>
              {children}
              <p className="mt-8 text-xs text-muted-foreground">
                Lab product UI. Tenant from JWT. No executions API. Not Grafana.
              </p>
            </main>
          </div>
        </div>
      ) : (
        <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-6 py-8" tabIndex={-1}>
          {children}
          <p className="mt-8 text-xs text-muted-foreground">
            Lab product UI. Tenant from JWT. No executions API. Not Grafana.
          </p>
        </main>
      )}
    </div>
  );
}
