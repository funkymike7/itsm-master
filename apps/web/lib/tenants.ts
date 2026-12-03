/**
 * Lab fixture names keyed by GET /me tenant_id.
 * /me does not return a tenant display name (FOUND-002 contract).
 * GET /tenants is FOUND-003 and must not be assumed here.
 */
export const LAB_TENANTS: Record<string, { slug: string; name: string }> = {
  "a1fa0000-0000-4000-8000-000000000001": {
    slug: "tenant-alpha",
    name: "Tenant Alpha",
  },
  "b2eb0000-0000-4000-8000-000000000002": {
    slug: "tenant-beta",
    name: "Tenant Beta",
  },
};

export type Me = {
  sub: string;
  email: string | null;
  tenant_id: string;
  roles: string[];
};

export function tenantNameFromMe(me: Pick<Me, "tenant_id">): string {
  return LAB_TENANTS[me.tenant_id]?.name ?? me.tenant_id;
}
