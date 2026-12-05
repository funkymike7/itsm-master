/** Static lab-user legend. Identity stays in Keycloak (D104). */

export const LAB_USER_LEGEND = [
  {
    username: "alpha.agent",
    tenant: "Tenant Alpha",
    roles: "engineer",
  },
  {
    username: "alpha.admin",
    tenant: "Tenant Alpha",
    roles: "tenant_admin",
  },
  {
    username: "beta.agent",
    tenant: "Tenant Beta",
    roles: "engineer",
  },
] as const;
