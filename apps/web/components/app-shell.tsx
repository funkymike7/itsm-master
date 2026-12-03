import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

type AppShellProps = {
  tenantName?: string | null;
  email?: string | null;
  children: React.ReactNode;
};

const focusRing =
  "rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

export function AppShell({ tenantName, email, children }: AppShellProps) {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground focus:ring-2 focus:ring-ring"
      >
        Skip to content
      </a>
      <header className="border-b border-border bg-card">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <Link href="/" className={`text-sm font-semibold tracking-tight ${focusRing}`}>
              ITSM Master
            </Link>
            <Badge variant="secondary">Phase 1 lab</Badge>
            {tenantName ? (
              <Badge variant="outline" data-testid="header-tenant-name">
                {tenantName}
              </Badge>
            ) : null}
          </div>
          <nav className="flex items-center gap-3 text-sm" aria-label="Primary">
            <Link
              className={`text-muted-foreground hover:text-foreground ${focusRing}`}
              href="/"
            >
              Home
            </Link>
            <Link
              className={`text-muted-foreground hover:text-foreground ${focusRing}`}
              href="/health"
            >
              Health
            </Link>
            {email ? (
              <span className="hidden text-muted-foreground sm:inline" data-testid="header-email">
                {email}
              </span>
            ) : null}
            {tenantName ? (
              <Button asChild variant="outline" size="sm">
                <a href="/api/auth/logout">Sign out</a>
              </Button>
            ) : (
              <Button asChild size="sm">
                <a href="/api/auth/login">Sign in</a>
              </Button>
            )}
          </nav>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-5xl px-6 py-8" tabIndex={-1}>
        {children}
      </main>
    </div>
  );
}
