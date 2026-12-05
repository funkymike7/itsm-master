import {
  canSeeAdmin,
  canSeeCatalog,
  canSeeKnowledge,
  canSeeNoc,
  canSeeReporting,
  canSeeWork,
} from "@/lib/roles";

export type NavItem = {
  href: string;
  label: string;
};

export type NavGroup = {
  id: string;
  label: string;
  items: NavItem[];
  visible: (roles: string[], signedIn: boolean) => boolean;
};

export const NAV_GROUPS: NavGroup[] = [
  {
    id: "work",
    label: "Work",
    visible: (roles) => canSeeWork(roles),
    items: [
      { href: "/desk", label: "Incidents" },
      { href: "/desk/problems", label: "Problems" },
      { href: "/desk/changes", label: "Changes" },
      { href: "/cmdb", label: "CMDB" },
    ],
  },
  {
    id: "operations",
    label: "Operations",
    visible: (roles) => canSeeNoc(roles),
    items: [{ href: "/noc", label: "NOC" }],
  },
  {
    id: "catalog",
    label: "Catalog",
    visible: (_roles, signedIn) => canSeeCatalog(signedIn),
    items: [
      { href: "/catalog", label: "Offerings" },
      { href: "/catalog/requests", label: "Requests" },
    ],
  },
  {
    id: "knowledge",
    label: "Knowledge",
    visible: (_roles, signedIn) => canSeeKnowledge(signedIn),
    items: [{ href: "/knowledge", label: "Articles" }],
  },
  {
    id: "reporting",
    label: "Reporting",
    visible: (roles) => canSeeReporting(roles),
    items: [{ href: "/reports", label: "Tenant metrics" }],
  },
  {
    id: "admin",
    label: "Admin",
    visible: (roles) => canSeeAdmin(roles),
    items: [
      { href: "/admin", label: "Overview" },
      { href: "/admin/tenants", label: "Tenants" },
      { href: "/admin/connectors", label: "Connectors" },
      { href: "/admin/targets", label: "Targets" },
      { href: "/admin/policies", label: "Policies" },
      { href: "/admin/forms", label: "Forms" },
      { href: "/admin/audit", label: "Audit" },
    ],
  },
  {
    id: "utility",
    label: "Utility",
    visible: () => true,
    items: [
      { href: "/", label: "Home" },
      { href: "/health", label: "Health" },
    ],
  },
];

export function visibleGroups(roles: string[], signedIn: boolean): NavGroup[] {
  return NAV_GROUPS.filter((group) => group.visible(roles, signedIn));
}

export function isActivePath(pathname: string, href: string): boolean {
  if (href === "/") {
    return pathname === "/";
  }
  if (href === "/desk") {
    if (pathname === "/desk" || pathname.startsWith("/desk/")) {
      return (
        pathname !== "/desk/problems" &&
        pathname !== "/desk/changes" &&
        !pathname.startsWith("/desk/problems/") &&
        !pathname.startsWith("/desk/changes/")
      );
    }
    return false;
  }
  if (href === "/catalog") {
    if (pathname === "/catalog" || pathname.startsWith("/catalog/")) {
      return (
        pathname !== "/catalog/requests" && !pathname.startsWith("/catalog/requests/")
      );
    }
    return false;
  }
  if (href === "/admin") {
    return pathname === "/admin";
  }
  return pathname === href || pathname.startsWith(`${href}/`);
}
