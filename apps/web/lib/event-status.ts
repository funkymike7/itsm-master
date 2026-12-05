/** Map event/group/service status to visible words. Never color-only. */

export function eventStatusLabel(status: string | undefined, suppressed?: boolean): string {
  const raw = (status ?? "").trim().toLowerCase();
  let label = "unknown";
  if (raw === "open" || raw === "cleared" || raw === "ok" || raw === "degraded" || raw === "down") {
    label = raw;
  } else if (raw) {
    label = raw;
  }
  if (suppressed) {
    return `${label} · suppressed`;
  }
  return label;
}

const SEVERITY_ROW: Record<string, string> = {
  critical: "bg-status-critical-soft text-foreground border-l-4 border-l-status-critical",
  major: "bg-status-high-soft text-foreground border-l-4 border-l-status-high",
  warning: "bg-status-warning-soft text-foreground border-l-4 border-l-status-high",
  minor: "bg-status-minor-soft text-foreground border-l-4 border-l-status-minor",
  info: "bg-muted text-foreground border-l-4 border-l-muted-foreground",
};

/** Light wash plus a left bar. Severity is still a word in the row. */
export function eventSeverityRowClass(severity: string | undefined): string {
  const raw = (severity ?? "").trim().toLowerCase();
  return SEVERITY_ROW[raw] ?? "text-foreground";
}
