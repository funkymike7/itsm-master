import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

function Glyph({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden
      className={cn("size-4 shrink-0", className)}
    >
      {children}
    </svg>
  );
}

/** Three-bar queue mark. Original to this lab shell. */
export function QueueMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden className={cn("size-8", className)}>
      <rect width="32" height="32" rx="7" className="fill-current opacity-20" />
      <rect x="7" y="17" width="4.5" height="8" rx="1" className="fill-current" />
      <rect x="13.75" y="12" width="4.5" height="13" rx="1" className="fill-current" />
      <rect x="20.5" y="7" width="4.5" height="18" rx="1" className="fill-current" />
    </svg>
  );
}

export function NavIcon({ href }: { href: string }) {
  if (href === "/") {
    return (
      <Glyph>
        <path d="M2.5 7.5 8 2.5l5.5 5V13a.5.5 0 0 1-.5.5H3a.5.5 0 0 1-.5-.5V7.5Z" className="stroke-current" strokeWidth="1.5" />
      </Glyph>
    );
  }
  if (href === "/health") {
    return (
      <Glyph>
        <path d="M2 8h3l1.5-3 2 6L10.5 8H14" className="stroke-current" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      </Glyph>
    );
  }
  if (href === "/desk") {
    return (
      <Glyph>
        <rect x="3" y="3.5" width="10" height="9" rx="1" className="stroke-current" strokeWidth="1.5" />
        <path d="M3 6.5h10" className="stroke-current" strokeWidth="1.5" />
      </Glyph>
    );
  }
  if (href === "/desk/problems") {
    return (
      <Glyph>
        <circle cx="8" cy="8" r="5" className="stroke-current" strokeWidth="1.5" />
        <path d="M8 5.5v3.2" className="stroke-current" strokeWidth="1.5" strokeLinecap="round" />
        <circle cx="8" cy="11" r=".7" className="fill-current" />
      </Glyph>
    );
  }
  if (href === "/desk/changes") {
    return (
      <Glyph>
        <path d="M4 8h8M9.5 5.5 12 8l-2.5 2.5" className="stroke-current" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      </Glyph>
    );
  }
  if (href === "/cmdb") {
    return (
      <Glyph>
        <rect x="2.5" y="2.5" width="4.5" height="4.5" rx=".5" className="stroke-current" strokeWidth="1.5" />
        <rect x="9" y="9" width="4.5" height="4.5" rx=".5" className="stroke-current" strokeWidth="1.5" />
        <path d="M5 7v2.5h4" className="stroke-current" strokeWidth="1.5" strokeLinejoin="round" />
      </Glyph>
    );
  }
  if (href === "/noc") {
    return (
      <Glyph>
        <circle cx="8" cy="8" r="1.2" className="fill-current" />
        <path d="M4.6 4.6a4.8 4.8 0 0 1 6.8 0M5.8 5.8a3.1 3.1 0 0 1 4.4 0" className="stroke-current" strokeWidth="1.5" strokeLinecap="round" />
      </Glyph>
    );
  }
  if (href === "/catalog") {
    return (
      <Glyph>
        <rect x="3" y="3.5" width="4" height="4" rx=".5" className="stroke-current" strokeWidth="1.5" />
        <rect x="9" y="3.5" width="4" height="4" rx=".5" className="stroke-current" strokeWidth="1.5" />
        <rect x="3" y="8.5" width="4" height="4" rx=".5" className="stroke-current" strokeWidth="1.5" />
        <rect x="9" y="8.5" width="4" height="4" rx=".5" className="stroke-current" strokeWidth="1.5" />
      </Glyph>
    );
  }
  if (href === "/catalog/requests") {
    return (
      <Glyph>
        <path d="M5 3.5h6l2 2V12.5H5V3.5Z" className="stroke-current" strokeWidth="1.5" strokeLinejoin="round" />
        <path d="M11 3.5v2h2" className="stroke-current" strokeWidth="1.5" />
      </Glyph>
    );
  }
  if (href === "/knowledge") {
    return (
      <Glyph>
        <path d="M3.5 4.5h4.2v8H4.2A.7.7 0 0 1 3.5 11.8V4.5Z" className="stroke-current" strokeWidth="1.5" />
        <path d="M12.5 4.5H8.3v8h3.5a.7.7 0 0 0 .7-.7V4.5Z" className="stroke-current" strokeWidth="1.5" />
      </Glyph>
    );
  }
  if (href === "/reports" || href === "/reporting") {
    return (
      <Glyph>
        <rect x="3" y="4" width="10" height="8" rx="1" className="stroke-current" strokeWidth="1.5" />
        <path d="M3 7h10M7 4v8" className="stroke-current" strokeWidth="1.5" />
      </Glyph>
    );
  }
  if (href.startsWith("/admin")) {
    return (
      <Glyph>
        <circle cx="8" cy="8" r="2" className="stroke-current" strokeWidth="1.5" />
        <path d="M8 3.5v1.2M8 11.3v1.2M3.5 8h1.2M11.3 8h1.2M4.8 4.8l.9.9M10.3 10.3l.9.9M11.2 4.8l-.9.9M5.7 10.3l-.9.9" className="stroke-current" strokeWidth="1.5" strokeLinecap="round" />
      </Glyph>
    );
  }
  return (
    <Glyph>
      <rect x="3.5" y="3.5" width="9" height="9" rx="1" className="stroke-current" strokeWidth="1.5" />
    </Glyph>
  );
}
