import Link from "next/link";

import { cn } from "@/lib/utils";

export type NocView = {
  id: string;
  label: string;
};

const stroke = {
  className: "stroke-current",
  strokeWidth: 1.5,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
};

function NocViewGlyph({ id }: { id: string }) {
  if (id === "stream") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <circle cx="3.2" cy="4.5" r="0.7" className="fill-current" />
        <circle cx="3.2" cy="8" r="0.7" className="fill-current" />
        <circle cx="3.2" cy="11.5" r="0.7" className="fill-current" />
        <path d="M5.4 4.5h7.4M5.4 8h7.4M5.4 11.5h7.4" {...stroke} />
      </svg>
    );
  }
  if (id === "groups") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <circle cx="6" cy="5.6" r="1.6" {...stroke} />
        <circle cx="10.6" cy="6" r="1.35" {...stroke} />
        <path d="M2.8 12.6c.5-2 1.8-3 3.2-3s2.7 1 3.2 3" {...stroke} />
        <path d="M9.2 12.6c.3-1.4 1.2-2.1 2.2-2.1 1.1 0 2 .7 2.4 2.1" {...stroke} />
      </svg>
    );
  }
  if (id === "windows") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <circle cx="8" cy="8" r="5.25" {...stroke} />
        <path d="M8 4.8V8l2.2 1.4" {...stroke} />
      </svg>
    );
  }
  if (id === "topology") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <circle cx="4" cy="4.5" r="1.45" {...stroke} />
        <circle cx="12" cy="4.5" r="1.45" {...stroke} />
        <circle cx="8" cy="12" r="1.45" {...stroke} />
        <path d="M5.3 5.2 6.8 10.6M10.7 5.2 9.2 10.6M5.5 4.5h5" {...stroke} />
      </svg>
    );
  }
  if (id === "graph") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <circle cx="3.6" cy="8" r="1.7" {...stroke} />
        <circle cx="12.4" cy="8" r="1.7" {...stroke} />
        <path d="M5.3 8h5.4" {...stroke} />
      </svg>
    );
  }
  if (id === "rca") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <circle cx="7" cy="7" r="3.35" {...stroke} />
        <path d="M9.5 9.5 13 13" {...stroke} />
      </svg>
    );
  }
  if (id === "impact") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <circle cx="8" cy="3.2" r="1.25" {...stroke} />
        <circle cx="3.6" cy="12.5" r="1.25" {...stroke} />
        <circle cx="12.4" cy="12.5" r="1.25" {...stroke} />
        <path d="M8 4.5v2.2M8 6.7 4.6 11.2M8 6.7l3.4 4.5" {...stroke} />
      </svg>
    );
  }
  if (id === "itsm") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <rect x="4" y="3.2" width="8" height="10" rx="1.2" {...stroke} />
        <path d="M6.2 2.6h3.6V4.2H6.2zM6.2 7.2h3.6M6.2 9.6h3.6" {...stroke} />
      </svg>
    );
  }
  if (id === "agents") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <rect x="3.4" y="5.2" width="9.2" height="6.6" rx="1.4" {...stroke} />
        <path d="M8 5.2V3.4" {...stroke} />
        <circle cx="8" cy="2.7" r="0.7" {...stroke} />
        <circle cx="6.3" cy="8.3" r="0.7" className="fill-current" />
        <circle cx="9.7" cy="8.3" r="0.7" className="fill-current" />
      </svg>
    );
  }
  if (id === "proposals") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <path d="M4.4 2.8h4.5L12.4 6.3v7H4.4z" {...stroke} />
        <path d="M8.8 2.9V6.3h3.5M6.3 8.8h3.5M6.3 11h2.2" {...stroke} />
      </svg>
    );
  }
  if (id === "replay") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <path d="M13 6.3A5 5 0 1 0 12.5 11" {...stroke} />
        <path d="M13 3.1v3.3H9.7" {...stroke} />
      </svg>
    );
  }
  if (id === "remediation") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <rect x="3" y="3" width="10" height="10" rx="2" {...stroke} />
        <path d="M8 5.4v5.2M5.4 8h5.2" {...stroke} />
      </svg>
    );
  }
  if (id === "test") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <path d="M9.1 2.2 4.5 8.8h3.1L6.7 13.8 11.6 7H8.5z" {...stroke} />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 16 16" fill="none" aria-hidden>
      <circle cx="8" cy="8" r="2" {...stroke} />
    </svg>
  );
}

export function NocViewNav({
  views,
  active,
}: {
  views: readonly NocView[];
  active: string | undefined;
}) {
  return (
    <nav aria-label="NOC views" className="flex flex-wrap gap-1">
      {views.map((item) => (
        <Link
          key={item.id}
          href={`/noc?view=${item.id}`}
          title={item.label}
          aria-label={item.label}
          data-testid={`noc-view-${item.id}`}
          aria-current={active === item.id ? "page" : undefined}
          className={cn(
            "group relative inline-flex size-9 items-center justify-center rounded-md border focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 [&_svg]:size-4",
            active === item.id
              ? "border-primary bg-primary text-primary-foreground"
              : "border-border text-muted-foreground hover:bg-muted",
          )}
        >
          <NocViewGlyph id={item.id} />
          <span
            aria-hidden
            className="pointer-events-none absolute top-full left-1/2 z-20 mt-1 -translate-x-1/2 whitespace-nowrap rounded-md bg-foreground px-2 py-1 text-xs font-medium text-background opacity-0 shadow-sm group-hover:opacity-100 group-focus-visible:opacity-100"
          >
            {item.label}
          </span>
        </Link>
      ))}
    </nav>
  );
}
