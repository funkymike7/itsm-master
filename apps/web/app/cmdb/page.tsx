import Link from "next/link";

import { AppShell } from "@/components/app-shell";
import { PageHeader } from "@/components/page-header";
import { ProblemAlert } from "@/components/problem-alert";
import { SortHeader } from "@/components/sort-header";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { listCmdbItems } from "@/lib/api";
import { CLASS_GROUPS, ciClassLabel } from "@/lib/cmdb";
import { loadCmdbPage } from "@/lib/cmdb-session";
import { nextSortDirection, parseSortDirection, sortRows } from "@/lib/table-sort";
import type { CmdbItem } from "@/lib/types";

export const dynamic = "force-dynamic";

const CMDB_COLUMNS = ["id", "name", "class", "platform", "lifecycle", "reconciliation"] as const;

function platformOf(item: CmdbItem): string {
  const value = item.attributes?.platform;
  return typeof value === "string" && value.trim() ? value : "—";
}

function cmdbValue(item: CmdbItem, column: string): string {
  if (column === "id") return item.display_id;
  if (column === "name") return item.name;
  if (column === "class") return ciClassLabel(item.ci_class);
  if (column === "platform") return platformOf(item);
  if (column === "lifecycle") return item.lifecycle ?? "unknown";
  return item.reconciliation_status ?? "unknown";
}

function cmdbSortHref(column: string, sort: string, direction: "asc" | "desc", ciClass: string): string {
  const params = new URLSearchParams();
  if (ciClass) params.set("ci_class", ciClass);
  params.set("sort", column);
  params.set("dir", nextSortDirection(sort, direction, column));
  return `/cmdb?${params.toString()}`;
}

export default async function CmdbListPage({
  searchParams,
}: {
  searchParams: Promise<{ ci_class?: string; cursor?: string; sort?: string; dir?: string }>;
}) {
  const ctx = await loadCmdbPage("Sign in to CMDB");
  if (!ctx.ok) {
    return ctx.node;
  }

  const params = await searchParams;
  const ciClass = params.ci_class?.trim() ?? "";
  const cursor = params.cursor?.trim() || undefined;
  const requestedSort = params.sort?.trim() ?? "";
  const sort = CMDB_COLUMNS.includes(requestedSort as (typeof CMDB_COLUMNS)[number])
    ? requestedSort
    : "";
  const direction = parseSortDirection(params.dir);
  const result = await listCmdbItems(ctx.token, {
    ciClass: ciClass || undefined,
    cursor,
    size: 200,
  });
  const loaded: CmdbItem[] = result.ok ? result.data.data : [];
  const items = sort ? sortRows(loaded, (item) => cmdbValue(item, sort), direction) : loaded;
  const nextCursor = result.ok ? result.data.next_cursor : null;

  return (
    <AppShell tenantName={ctx.tenantName} email={ctx.me.email} roles={ctx.me.roles}>
      <div className="space-y-6">
        <PageHeader
          title="CMDB"
          description="Lab configuration items from GET /api/v1/cmdb/items. Device classes cover Linux, Windows, AWS, and Azure virtual machines and containers. Tenant comes from the token. Topology maps stay on NOC. This workspace is not Grafana. This UI does not call the executions API."
          action={
            <Button asChild>
              <Link href="/cmdb/new">Create item</Link>
            </Button>
          }
        />
        <article className="overflow-hidden rounded-lg border border-border bg-card">
          <header className="bg-primary px-4 py-2 text-primary-foreground">
            <h2 className="text-sm font-semibold">Configuration items</h2>
          </header>
          <div className="space-y-4 px-4 py-4">
            <form method="get" className="flex flex-wrap items-end gap-3">
              <div className="space-y-1">
                <label htmlFor="ci_class" className="text-sm font-medium">
                  Class
                </label>
                <Select id="ci_class" name="ci_class" defaultValue={ciClass} className="w-64">
                  <option value="">All classes</option>
                  {CLASS_GROUPS.map((group) => (
                    <optgroup key={group.label} label={group.label}>
                      {group.values.map((value) => (
                        <option key={value} value={value}>
                          {ciClassLabel(value)}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </Select>
              </div>
              <Button type="submit" variant="outline">
                Filter
              </Button>
            </form>
            {!result.ok ? (
              <ProblemAlert problem={result.problem} />
            ) : items.length === 0 ? (
              <p className="text-sm text-muted-foreground" data-testid="cmdb-empty">
                No configuration items in this filter.
              </p>
            ) : (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="data-table w-full min-w-[48rem] text-left">
                  <caption className="sr-only">Configuration items for the signed-in tenant</caption>
                  <thead className="bg-primary text-primary-foreground">
                    <tr>
                      {(
                        [
                          ["id", "ID"],
                          ["name", "Name"],
                          ["class", "Class"],
                          ["platform", "Platform"],
                          ["lifecycle", "Lifecycle"],
                          ["reconciliation", "Reconciliation"],
                        ] as const
                      ).map(([key, label]) => (
                        <SortHeader
                          key={key}
                          label={label}
                          active={sort === key}
                          direction={direction}
                          href={cmdbSortHref(key, sort, direction, ciClass)}
                          className="px-3 py-2 font-medium text-primary-foreground"
                        />
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((item) => (
                      <tr key={item.id} className="border-t border-border">
                        <td className="px-3 py-2">
                          <Link
                            className="font-mono text-primary underline underline-offset-2 hover:text-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            href={`/cmdb/${item.id}`}
                          >
                            {item.display_id}
                          </Link>
                        </td>
                        <td className="px-3 py-2">{item.name}</td>
                        <td className="px-3 py-2" data-testid="cmdb-class">
                          {ciClassLabel(item.ci_class)}
                        </td>
                        <td className="px-3 py-2">{platformOf(item)}</td>
                        <td className="px-3 py-2">
                          <StatusBadge label={item.lifecycle ?? "unknown"} />
                        </td>
                        <td className="px-3 py-2">
                          <StatusBadge label={item.reconciliation_status ?? "unknown"} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {nextCursor ? (
              <p className="text-sm">
                <Link
                  className="text-primary underline-offset-2 hover:underline"
                  href={`/cmdb?${new URLSearchParams({
                    ...(ciClass ? { ci_class: ciClass } : {}),
                    ...(sort ? { sort, dir: direction } : {}),
                    cursor: nextCursor,
                  }).toString()}`}
                >
                  Next page
                </Link>
              </p>
            ) : null}
          </div>
        </article>
      </div>
    </AppShell>
  );
}
