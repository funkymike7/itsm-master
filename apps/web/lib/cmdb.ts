/** Lab CMDB form enums. Matches cmdb.items CHECKs. Not a graph vendor. */

export const TOPOLOGY_CLASSES = [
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

export const DEVICE_CLASSES = [
  "linux_virtual_machine",
  "linux_container",
  "windows_virtual_machine",
  "windows_container",
  "aws_virtual_machine",
  "aws_container",
  "azure_virtual_machine",
  "azure_container",
] as const;

export const CI_CLASSES = [...TOPOLOGY_CLASSES, ...DEVICE_CLASSES] as const;

export const CI_CLASS_LABELS: Record<(typeof CI_CLASSES)[number], string> = {
  business_service: "Business service",
  application_service: "Application service",
  cluster: "Cluster",
  namespace: "Namespace",
  workload: "Workload",
  host: "Host",
  database: "Database",
  network: "Network",
  cloud_resource: "Cloud resource",
  software: "Software",
  linux_virtual_machine: "Linux virtual machine",
  linux_container: "Linux container",
  windows_virtual_machine: "Windows virtual machine",
  windows_container: "Windows container",
  aws_virtual_machine: "AWS virtual machine",
  aws_container: "AWS container",
  azure_virtual_machine: "Azure virtual machine",
  azure_container: "Azure container",
};

export const CLASS_GROUPS = [
  { label: "Services and topology", values: TOPOLOGY_CLASSES },
  { label: "Lab device types", values: DEVICE_CLASSES },
] as const;

export function ciClassLabel(value: string): string {
  if ((CI_CLASSES as readonly string[]).includes(value)) {
    return CI_CLASS_LABELS[value as (typeof CI_CLASSES)[number]];
  }
  return value;
}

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

export const REL_TYPE_LABELS: Record<(typeof RELATIONSHIP_TYPES)[number], string> = {
  depends_on: "depends on",
  runs_on: "runs on",
  hosted_by: "hosted by",
  connects_to: "connects to",
  contains: "contains",
  managed_by: "managed by",
  provides_service: "provides service",
};

export function relTypeLabel(value: string): string {
  if ((RELATIONSHIP_TYPES as readonly string[]).includes(value)) {
    return REL_TYPE_LABELS[value as (typeof RELATIONSHIP_TYPES)[number]];
  }
  return value;
}

export const ITEM_SOURCES = ["manual", "synthetic_lab"] as const;

export type CiClass = (typeof CI_CLASSES)[number];

export function isCiClass(value: string): value is CiClass {
  return (CI_CLASSES as readonly string[]).includes(value);
}
