"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { isActivePath, visibleGroups } from "@/lib/nav-config";
import { cn } from "@/lib/utils";

const focusRing =
  "rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2";

export function AppSidebar({ roles }: { roles: string[] }) {
  const pathname = usePathname() ?? "/";
  const groups = visibleGroups(roles, true);

  return (
    <nav aria-label="ITSM Master" className="flex flex-col px-2 py-3">
      {groups.map((group) => (
        <div key={group.id} className="mb-1">
          <p className="px-2.5 pb-1 pt-3 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            {group.label}
          </p>
          {group.items.map((item) => {
            const active = isActivePath(pathname, item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "block rounded border-l-[3px] border-l-transparent px-2.5 py-2 text-[13px] text-muted-foreground hover:bg-primary-soft hover:text-primary",
                  focusRing,
                  active && "border-l-primary bg-primary-soft font-semibold text-primary",
                )}
                aria-current={active ? "page" : undefined}
              >
                {item.label}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}
