/** Presentation-only nav gating from GET /me.roles. RLS still isolates tenants. */

function hasAny(roles: string[], wanted: string[]): boolean {
  const set = new Set(roles.map((role) => role.toLowerCase()));
  return wanted.some((role) => set.has(role));
}

/** Incidents / problems / changes. Hidden for requester-only and auditor-only (D132). */
export function canSeeWork(roles: string[]): boolean {
  return hasAny(roles, ["service_desk", "noc", "engineer", "tenant_admin"]);
}

export function canSeeNoc(roles: string[]): boolean {
  return hasAny(roles, ["noc", "engineer", "tenant_admin"]);
}

export function canSeeCatalog(signedIn: boolean): boolean {
  return signedIn;
}

export function canSeeKnowledge(signedIn: boolean): boolean {
  return signedIn;
}

export function canSeeReporting(roles: string[]): boolean {
  return hasAny(roles, ["engineer", "tenant_admin", "auditor"]);
}

export function canSeeAdmin(roles: string[]): boolean {
  return hasAny(roles, ["tenant_admin"]);
}
