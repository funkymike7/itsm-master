import Link from "next/link";

export function JsonBlock({ value }: { value: unknown }) {
  return (
    <pre className="overflow-x-auto rounded-md border border-border bg-muted p-3 font-mono text-xs">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export function NextPageLink({ href, cursor }: { href: string; cursor: string | null | undefined }) {
  if (!cursor) {
    return null;
  }
  const separator = href.includes("?") ? "&" : "?";
  return (
    <p className="text-sm">
      <Link
        href={`${href}${separator}cursor=${encodeURIComponent(cursor)}`}
        className="font-medium text-primary underline-offset-2 hover:text-primary-hover hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        Next page
      </Link>
    </p>
  );
}

export function BackLink({ href, label }: { href: string; label: string }) {
  return (
    <Link
      href={href}
      className="text-sm font-medium text-primary underline-offset-2 hover:text-primary-hover hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {label}
    </Link>
  );
}
