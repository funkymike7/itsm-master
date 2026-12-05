"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState, useTransition } from "react";

import { applyEventSelectionAction } from "@/app/noc/actions";
import { SelectionBar, selectionNotice } from "@/components/selection-actions";
import { SortHeader } from "@/components/sort-header";
import { StatusBadge } from "@/components/status-badge";
import { ownerLabel } from "@/lib/event-operator";
import type { SortDirection } from "@/lib/table-sort";

const ACTIONS = [
  { id: "own", label: "Take ownership" },
  { id: "close", label: "Close" },
  { id: "acknowledge", label: "Acknowledge" },
  { id: "suppress", label: "Suppress" },
];

export type StreamRow = {
  id: string;
  displayId: string;
  href: string;
  statusLabel: string;
  severity: string;
  rowClass: string;
  technology: string;
  hostName: string | null;
  hostHref: string | null;
  summary: string;
  groupHref: string | null;
  recordVersion: number;
  owner: string | null;
  acknowledged: boolean;
};

const linkClass =
  "text-primary underline underline-offset-2 hover:text-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

export function EventStream({
  rows,
  headers,
  viewerSub,
  viewerEmail,
}: {
  rows: StreamRow[];
  headers: { key: string; label: string; active: boolean; direction: SortDirection; href: string }[];
  viewerSub: string;
  viewerEmail: string | null;
}) {
  const router = useRouter();
  const [selected, setSelected] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const selectedSet = useMemo(() => new Set(selected), [selected]);
  const allSelected = rows.length > 0 && rows.every((row) => selectedSet.has(row.id));

  function toggle(id: string) {
    setSelected((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );
  }

  function toggleAll() {
    setSelected(allSelected ? [] : rows.map((row) => row.id));
  }

  function apply(action: string, _reason: string) {
    const items = rows
      .filter((row) => selectedSet.has(row.id))
      .map((row) => ({ id: row.id, displayId: row.displayId, recordVersion: row.recordVersion }));
    startTransition(async () => {
      const result = await applyEventSelectionAction({ action, items });
      setNotice(selectionNotice(result));
      setSelected([]);
      router.refresh();
    });
  }

  return (
    <div className="space-y-3">
      <SelectionBar
        count={selected.length}
        noun={selected.length === 1 ? "event" : "events"}
        actions={ACTIONS}
        pending={pending}
        notice={notice}
        onApply={apply}
      />
      <p className="text-xs text-muted-foreground">
        Close clears the event and removes it from this open view. Take ownership, acknowledge,
        and suppress stay on the event.
      </p>
      <div className="overflow-x-auto rounded-md border border-border">
        <table className="data-table w-full min-w-[40rem] text-left">
          <caption className="sr-only">Open event stream for the signed-in tenant</caption>
          <thead className="bg-muted">
            <tr>
              <th scope="col" className="px-3 py-2">
                <input
                  type="checkbox"
                  aria-label="Select all events on this page"
                  checked={allSelected}
                  onChange={toggleAll}
                />
              </th>
              {headers.map((header) => (
                <SortHeader
                  key={header.key}
                  label={header.label}
                  active={header.active}
                  direction={header.direction}
                  href={header.href}
                />
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={row.id}
                data-severity={row.severity}
                className={`border-t border-border ${row.rowClass}`}
              >
                <td className="px-3 py-2">
                  <input
                    type="checkbox"
                    aria-label={`Select ${row.displayId}`}
                    data-testid={`select-${row.displayId}`}
                    checked={selectedSet.has(row.id)}
                    onChange={() => toggle(row.id)}
                  />
                </td>
                <td className="whitespace-nowrap px-3 py-2 font-mono">
                  <Link className={linkClass} href={row.href}>
                    {row.displayId}
                  </Link>
                </td>
                <td className="px-3 py-2">
                  <StatusBadge label={row.statusLabel} />
                  {row.acknowledged ? (
                    <span className="mt-1 block text-xs">Acknowledged</span>
                  ) : null}
                </td>
                <td className="px-3 py-2">
                  <StatusBadge label={row.severity} />
                </td>
                <td className="px-3 py-2" data-testid="noc-technology">
                  {row.technology}
                </td>
                <td className="px-3 py-2" data-testid="noc-host">
                  {row.hostHref && row.hostName ? (
                    <Link className={linkClass} href={row.hostHref}>
                      {row.hostName}
                    </Link>
                  ) : (
                    "—"
                  )}
                </td>
                <td className="px-3 py-2">
                  {row.summary}
                  {row.owner ? (
                    <span className="mt-1 block text-xs" data-testid={`owner-${row.displayId}`}>
                      Owner {ownerLabel(row.owner, viewerSub, viewerEmail)}
                    </span>
                  ) : null}
                </td>
                <td className="px-3 py-2">
                  {row.groupHref ? (
                    <Link className={linkClass} href={row.groupHref}>
                      Group
                    </Link>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
