import { Badge } from "@/components/ui/badge";

type StatusBadgeProps = {
  label: string;
  className?: string;
};

/** Status is always visible as text; color is not the only channel. */
export function StatusBadge({ label, className }: StatusBadgeProps) {
  return (
    <Badge variant="outline" className={className}>
      {label}
    </Badge>
  );
}
