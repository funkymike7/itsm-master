/** Lab event bodies for the NOC class dropdown. Not a live collector. */

import { CI_CLASSES, ciClassLabel } from "@/lib/cmdb";

type ClassName = (typeof CI_CLASSES)[number];

type ClassProbe = {
  summary: string;
  severity: "critical" | "major" | "warning" | "minor" | "info";
  errorCode: string;
  metricName: string;
  metricValue: number;
};

export const CLASS_PROBES: Record<ClassName, ClassProbe> = {
  business_service: {
    summary: "checkout success rate dropped",
    severity: "major",
    errorCode: "SLO_BREACH",
    metricName: "success_pct",
    metricValue: 82,
  },
  application_service: {
    summary: "request error rate climbed",
    severity: "major",
    errorCode: "HTTP_5XX",
    metricName: "error_rate",
    metricValue: 11,
  },
  cluster: {
    summary: "control plane not ready",
    severity: "critical",
    errorCode: "API_UNAVAILABLE",
    metricName: "ready_nodes",
    metricValue: 1,
  },
  namespace: {
    summary: "pod restart budget exhausted",
    severity: "major",
    errorCode: "RESTART_BUDGET",
    metricName: "restarts",
    metricValue: 8,
  },
  workload: {
    summary: "scrape target down",
    severity: "warning",
    errorCode: "TARGET_DOWN",
    metricName: "up",
    metricValue: 0,
  },
  host: {
    summary: "disk latency above threshold",
    severity: "critical",
    errorCode: "EIO",
    metricName: "disk_await_ms",
    metricValue: 220,
  },
  database: {
    summary: "connection slots exhausted",
    severity: "major",
    errorCode: "53300",
    metricName: "connections",
    metricValue: 180,
  },
  network: {
    summary: "packet loss on the app VLAN",
    severity: "warning",
    errorCode: "PACKET_LOSS",
    metricName: "loss_pct",
    metricValue: 8,
  },
  cloud_resource: {
    summary: "cloud API throttled",
    severity: "warning",
    errorCode: "THROTTLE",
    metricName: "throttle_count",
    metricValue: 40,
  },
  software: {
    summary: "probe check failed",
    severity: "warning",
    errorCode: "PROBE_FAIL",
    metricName: "failed_checks",
    metricValue: 3,
  },
  linux_virtual_machine: {
    summary: "disk await 240ms",
    severity: "critical",
    errorCode: "EIO",
    metricName: "disk_await_ms",
    metricValue: 240,
  },
  linux_container: {
    summary: "upstream timeout",
    severity: "major",
    errorCode: "504",
    metricName: "upstream_timeout_ms",
    metricValue: 8000,
  },
  windows_virtual_machine: {
    summary: "Netlogon 5722",
    severity: "critical",
    errorCode: "5722",
    metricName: "failed_logons",
    metricValue: 60,
  },
  windows_container: {
    summary: "authentication failures",
    severity: "major",
    errorCode: "0x80090322",
    metricName: "auth_failures",
    metricValue: 40,
  },
  aws_virtual_machine: {
    summary: "instance status check failed",
    severity: "critical",
    errorCode: "INSTANCE_STATUS",
    metricName: "status_check_failed",
    metricValue: 1,
  },
  aws_container: {
    summary: "task stopped",
    severity: "major",
    errorCode: "TASK_STOPPED",
    metricName: "exit_code",
    metricValue: 137,
  },
  azure_virtual_machine: {
    summary: "CPU saturation",
    severity: "critical",
    errorCode: "CPU_SATURATION",
    metricName: "cpu_pct",
    metricValue: 98,
  },
  azure_container: {
    summary: "OOMKilled",
    severity: "major",
    errorCode: "OOMKILLED",
    metricName: "restart_count",
    metricValue: 7,
  },
};

export type LabEventItem = {
  external_id?: string | null;
  name?: string | null;
};

export function isEventTestClass(value: string): value is ClassName {
  return (CI_CLASSES as readonly string[]).includes(value);
}

export function labEventBody(
  ciClass: string,
  item?: LabEventItem,
  now = new Date(),
  nonce = "",
) {
  if (!isEventTestClass(ciClass)) {
    throw new Error("unknown class");
  }
  const probe = CLASS_PROBES[ciClass];
  const identity = item?.external_id?.trim() || `lab:test:${ciClass}`;
  const name = item?.name?.trim() || ciClassLabel(ciClass);
  const suffix = nonce || String(now.getTime());
  return {
    source: "synthetic_lab",
    external_id: `lab-test:${ciClass}:${suffix}`,
    event_class: "alert",
    severity: probe.severity,
    status: "open",
    summary: `${name}: ${probe.summary}`,
    observed_at: now.toISOString(),
    resource: { identity, name },
    labels: {
      technology: ciClass,
      technology_label: ciClassLabel(ciClass),
      estate_chain: "event-test",
      origin: "event-test",
    },
    metrics: { name: probe.metricName, value: probe.metricValue },
    extensions: { error_code: probe.errorCode, ci_class: ciClass },
  };
}
