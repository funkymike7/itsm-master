import Link from "next/link";

import type { SortDirection } from "@/lib/table-sort";

export function SortHeader({
  label,
  active,
  direction,
  href,
  className = "px-3 py-2 font-medium",
}: {
  label: string;
  active: boolean;
  direction: SortDirection;
  href: string;
  className?: string;
}) {
  const next = active && direction === "asc" ? "descending" : "ascending";
  return (
    <th
      scope="col"
      aria-sort={active ? (direction === "asc" ? "ascending" : "descending") : "none"}
      className={className}
    >
      <Link
        href={href}
        className="inline-flex items-center gap-1 rounded-sm text-inherit underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        aria-label={`Sort by ${label}, ${next}`}
      >
        {label}
        {active ? <span aria-hidden="true">{direction === "asc" ? "↑" : "↓"}</span> : null}
      </Link>
    </th>
  );
}
