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
      <header className="flex h-14 items-center gap-3 bg-primary px-4 text-primary-foreground">
        <Link
          href="/"
          className={`text-sm font-semibold tracking-tight text-primary-foreground hover:text-primary-foreground ${focusRing} focus-visible:ring-offset-primary`}
        >
          ITSM Master
        </Link>
        <Badge
          variant="outline"
          className="border-primary-foreground/40 bg-primary-hover text-primary-foreground"
        >
          Lab
        </Badge>
        {tenantName ? (
          <Badge
            variant="outline"
            className="border-primary-foreground/40 text-primary-foreground"
            data-testid="header-tenant-name"
          >
            {tenantName}
          </Badge>
        ) : null}
        <div className="ml-auto flex items-center gap-3">
          {signedIn ? (
            <>
              {email ? (
                <span
                  className="hidden text-primary-foreground/85 sm:inline"
                  data-testid="header-email"
                >
                  {email}
                </span>
              ) : null}
              <Button
                asChild
                variant="ghost"
                size="sm"
                className="text-primary-foreground hover:bg-primary-hover hover:text-primary-foreground"
              >
                <a href="/api/auth/logout" className="text-primary-foreground hover:text-primary-foreground">
                  Sign out
                </a>
              </Button>
            </>
          ) : (
            <nav className="flex items-center gap-3 text-sm" aria-label="Utility">
              <Link
                className={`text-primary-foreground/90 hover:text-primary-foreground ${focusRing} focus-visible:ring-offset-primary`}
                href="/health"
              >
                Health
              </Link>
              <Button
                asChild
                size="sm"
                className="bg-card text-primary hover:bg-primary-soft"
              >
                <a href="/api/auth/login" className="text-primary hover:text-primary">
                  Sign in
                </a>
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
