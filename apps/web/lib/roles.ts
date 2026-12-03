/** Presentation-only nav gating from GET /me.roles. RLS still isolates tenants. */

export function canSeeDesk(signedIn: boolean): boolean {
  return signedIn;
}

export function canSeeNoc(roles: string[]): boolean {
  return hasAny(roles, ["noc", "engineer", "tenant_admin"]);
}

export function canSeeCatalog(signedIn: boolean): boolean {
  return signedIn;
}

export function canSeeAdmin(roles: string[]): boolean {
  return hasAny(roles, ["tenant_admin"]);
}

function hasAny(roles: string[], wanted: string[]): boolean {
  const set = new Set(roles.map((role) => role.toLowerCase()));
  return wanted.some((role) => set.has(role));
}
