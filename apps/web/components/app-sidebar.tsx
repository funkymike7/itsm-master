"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { NavIcon, QueueMark } from "@/components/nav-icons";
import { isActivePath, visibleGroups } from "@/lib/nav-config";
import { cn } from "@/lib/utils";

const focusRing =
  "rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-foreground focus-visible:ring-offset-2 focus-visible:ring-offset-primary";

export function AppSidebar({
  roles,
  tenantName,
  email,
  identityTestIds = false,
}: {
  roles: string[];
  tenantName?: string | null;
  email?: string | null;
  identityTestIds?: boolean;
}) {
  const pathname = usePathname() ?? "/";
  const groups = visibleGroups(roles, true);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-start gap-2.5 px-3 pb-4 pt-4">
        <QueueMark className="text-primary-foreground" />
        <div className="min-w-0">
          <Link
            href="/"
            className={`block text-sm font-semibold tracking-tight text-primary-foreground ${focusRing}`}
          >
            ITSM Master
          </Link>
          <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-primary-foreground/75">
            Lab
          </p>
          {tenantName ? (
            <p
              className="mt-1 truncate text-xs text-primary-foreground/80"
              data-testid={identityTestIds ? "header-tenant-name" : undefined}
            >
              {tenantName}
            </p>
          ) : null}
        </div>
      </div>
      <nav aria-label="ITSM Master" className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {groups.map((group) => (
          <div key={group.id} className="mb-1">
            <p className="px-2.5 pb-1 pt-3 text-[11px] font-semibold uppercase tracking-[0.14em] text-primary-foreground/70">
              {group.label}
            </p>
            {group.items.map((item) => {
              const active = isActivePath(pathname, item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center gap-2 rounded-md px-2.5 py-2 text-[13px] text-primary-foreground/80 hover:bg-primary-hover hover:text-primary-foreground",
                    focusRing,
                    active && "bg-primary-hover font-semibold text-primary-foreground",
                  )}
                  aria-current={active ? "page" : undefined}
                >
                  <NavIcon href={item.href} />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </div>
        ))}
      </nav>
      <div className="mt-auto border-t border-primary-foreground/20 px-3 py-3">
        {email ? (
          <p
            className="truncate text-xs text-primary-foreground/85"
            data-testid={identityTestIds ? "header-email" : undefined}
          >
            {email}
          </p>
        ) : null}
        <a
          href="/api/auth/logout"
          className={`mt-2 inline-flex text-xs font-medium text-primary-foreground underline-offset-2 hover:underline ${focusRing}`}
        >
          Sign out
        </a>
      </div>
    </div>
  );
}
