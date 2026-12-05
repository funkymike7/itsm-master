/** Lab CMDB form enums. Matches cmdb.items CHECKs. Not a graph vendor. */

export const CI_CLASSES = [
  "business_service",
  "application_service",
  "cluster",
  "namespace",
  "workload",
  "host",
  "database",
  "network",
  "cloud_resource",
  "software",
] as const;

export const LIFECYCLES = ["ordered", "in_service", "retired", "stale"] as const;

export const RECONCILIATION_STATUSES = ["ok", "conflict", "stale"] as const;

export const RELATIONSHIP_TYPES = [
  "depends_on",
  "runs_on",
  "hosted_by",
  "connects_to",
  "contains",
  "managed_by",
  "provides_service",
] as const;

export const ITEM_SOURCES = ["manual", "synthetic_lab"] as const;

export type CiClass = (typeof CI_CLASSES)[number];

export function isCiClass(value: string): value is CiClass {
  return (CI_CLASSES as readonly string[]).includes(value);
}
