import Link from "next/link";

import { AppSidebar } from "@/components/app-sidebar";
import { QueueMark } from "@/components/nav-icons";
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
      {signedIn ? (
        <div className="flex min-h-screen flex-1">
          <aside className="hidden w-[16.5rem] shrink-0 bg-primary text-primary-foreground md:flex md:flex-col">
            <AppSidebar
              roles={roles}
              tenantName={tenantName}
              email={email}
              identityTestIds
            />
          </aside>
          <div className="flex min-w-0 flex-1 flex-col">
            <details className="bg-primary text-primary-foreground md:hidden">
              <summary className={`cursor-pointer px-4 py-3 text-sm font-medium ${focusRing} focus-visible:ring-primary-foreground`}>
                Menu
              </summary>
              <AppSidebar roles={roles} tenantName={tenantName} email={email} />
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
        <>
          <header className="flex h-14 items-center gap-3 bg-primary px-4 text-primary-foreground">
            <QueueMark className="size-7 text-primary-foreground" />
            <Link
              href="/"
              className={`text-sm font-semibold tracking-tight text-primary-foreground hover:text-primary-foreground ${focusRing} focus-visible:ring-offset-primary`}
            >
              ITSM Master
            </Link>
            <span className="text-[11px] font-medium uppercase tracking-[0.14em] text-primary-foreground/75">
              Lab
            </span>
            <div className="ml-auto flex items-center gap-3">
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
            </div>
          </header>
          <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-6 py-8" tabIndex={-1}>
            {children}
            <p className="mt-8 text-xs text-muted-foreground">
              Lab product UI. Tenant from JWT. No executions API. Not Grafana.
            </p>
          </main>
        </>
      )}
    </div>
  );
}
