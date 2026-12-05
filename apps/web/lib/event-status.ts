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
