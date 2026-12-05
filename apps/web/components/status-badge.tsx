import { Badge } from "@/components/ui/badge";

import { cn } from "@/lib/utils";

type StatusBadgeProps = {
  label: string;
  className?: string;
};

function toneClass(label: string): string {
  const raw = label.trim().toLowerCase();
  if (
    raw.includes("critical") ||
    raw === "p1" ||
    raw === "down" ||
    raw === "breached"
  ) {
    return "border-l-2 border-l-status-critical bg-status-critical-soft text-status-critical";
  }
  if (
    raw.includes("high") ||
    raw === "major" ||
    raw === "p2" ||
    raw === "warning" ||
    raw === "degraded"
  ) {
    return "border-l-2 border-l-status-high bg-status-high-soft text-status-high";
  }
  if (raw === "minor") {
    return "border-l-2 border-l-status-minor bg-status-minor-soft text-status-minor";
  }
  if (
    raw === "ok" ||
    raw === "resolved" ||
    raw === "cleared" ||
    raw === "closed" ||
    raw === "success" ||
    raw === "met"
  ) {
    return "border-l-2 border-l-status-ok bg-status-ok-soft text-status-ok";
  }
  return "";
}

/** Status is always visible as text; color is not the only channel. */
export function StatusBadge({ label, className }: StatusBadgeProps) {
  return (
    <Badge variant="outline" className={cn(toneClass(label), className)}>
      {label}
    </Badge>
  );
}
