/** Map GET /sla/timers rows to visible text. Never color-only (spec §13). */

export type SlaTimer = {
  id: string;
  incident_id: string;
  clock_type: string;
  status: string;
  target_seconds?: number | null;
};

export type SlaDisplay = {
  status: "breached" | "paused" | "running" | "met" | "unknown";
  label: string;
};

const RUNNING = new Set(["running", "open", "active", "ticking"]);
const MET = new Set(["met", "completed", "stopped", "satisfied"]);

export function slaStatusFromTimer(status: string | undefined): SlaDisplay["status"] {
  const raw = (status ?? "").trim().toLowerCase();
  if (!raw) {
    return "unknown";
  }
  if (raw === "breached") {
    return "breached";
  }
  if (raw === "paused") {
    return "paused";
  }
  if (RUNNING.has(raw)) {
    return "running";
  }
  if (MET.has(raw)) {
    return "met";
  }
  return "unknown";
}

export function formatSlaTimer(timer: SlaTimer | undefined): SlaDisplay {
  if (!timer) {
    return { status: "unknown", label: "Unknown" };
  }
  const status = slaStatusFromTimer(timer.status);
  const statusWord =
    status === "unknown" ? (timer.status?.trim() || "Unknown") : titleCase(status);
  const clock = timer.clock_type?.trim() || "clock";
  const target =
    typeof timer.target_seconds === "number" ? `${timer.target_seconds}s target` : "no target";
  return { status, label: `${statusWord} · ${clock} · ${target}` };
}

export function slaForIncident(incidentId: string, timers: SlaTimer[]): SlaDisplay {
  const mine = timers.filter((timer) => timer.incident_id === incidentId);
  if (mine.length === 0) {
    return { status: "unknown", label: "Unknown" };
  }
  const preferred =
    mine.find((timer) => timer.clock_type === "restoration") ??
    mine.find((timer) => timer.clock_type === "response") ??
    mine[0];
  return formatSlaTimer(preferred);
}

function titleCase(value: string): string {
  return value.slice(0, 1).toUpperCase() + value.slice(1);
}
