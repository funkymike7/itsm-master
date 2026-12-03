import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { canSeeAdmin, canSeeCatalog, canSeeDesk, canSeeNoc } from "@/lib/roles";
import { cn } from "@/lib/utils";

type AppShellProps = {
  tenantName?: string | null;
  email?: string | null;
  roles?: string[];
  children: React.ReactNode;
  wide?: boolean;
};

const focusRing =
  "rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

export function AppShell({
  tenantName,
  email,
  roles = [],
  children,
  wide = false,
}: AppShellProps) {
  const signedIn = Boolean(tenantName);
  return (
    <div className="min-h-screen bg-background text-foreground">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground focus:ring-2 focus:ring-ring"
      >
        Skip to content
      </a>
      <header className="border-b border-border bg-card">
        <div
          className={cn(
            "mx-auto flex items-center justify-between gap-4 px-6 py-4",
            wide ? "max-w-7xl" : "max-w-5xl",
          )}
        >
          <div className="flex items-center gap-3">
            <Link href="/" className={`text-sm font-semibold tracking-tight ${focusRing}`}>
              ITSM Master
            </Link>
            <Badge variant="secondary">Lab</Badge>
            {tenantName ? (
              <Badge variant="outline" data-testid="header-tenant-name">
                {tenantName}
              </Badge>
            ) : null}
          </div>
          <nav className="flex flex-wrap items-center gap-3 text-sm" aria-label="Primary">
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
            {canSeeDesk(signedIn) ? (
              <Link
                className={`text-muted-foreground hover:text-foreground ${focusRing}`}
                href="/desk"
              >
                Desk
              </Link>
            ) : null}
            {signedIn && canSeeNoc(roles) ? (
              <Link
                className={`text-muted-foreground hover:text-foreground ${focusRing}`}
                href="/noc"
              >
                NOC
              </Link>
            ) : null}
            {canSeeCatalog(signedIn) ? (
              <DisabledNav label="Catalog" title="Catalog workspace lands in ITSM-CAT-001" />
            ) : null}
            {signedIn && canSeeAdmin(roles) ? (
              <DisabledNav label="Admin" title="Admin workspace lands in ITSM-ADM-001" />
            ) : null}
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
      <main
        id="main"
        className={cn("mx-auto px-6 py-8", wide ? "max-w-7xl" : "max-w-5xl")}
        tabIndex={-1}
      >
        {children}
      </main>
    </div>
  );
}

function DisabledNav({ label, title }: { label: string; title: string }) {
  return (
    <span
      className="cursor-not-allowed text-muted-foreground/70"
      title={title}
      aria-disabled="true"
    >
      {label}
    </span>
  );
}
