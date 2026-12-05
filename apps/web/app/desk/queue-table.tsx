"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { StatusBadge } from "@/components/status-badge";
import { loadDeskQueueView, saveDeskQueueView } from "@/lib/saved-views";
import { slaForIncident, type SlaTimer } from "@/lib/sla";
import type { Incident } from "@/lib/types";

const COLUMNS = [
  { id: "display_id", label: "ID" },
  { id: "state", label: "State" },
  { id: "priority", label: "Priority" },
  { id: "sla", label: "SLA" },
  { id: "summary", label: "Summary" },
  { id: "updated_at", label: "Updated" },
] as const;

type ColumnId = (typeof COLUMNS)[number]["id"];

export function QueueTable({
  incidents,
  timers,
  tenantId,
  sub,
}: {
  incidents: Incident[];
  timers: SlaTimer[];
  tenantId: string;
  sub: string;
}) {
  const [hidden, setHidden] = useState<string[]>(() => loadDeskQueueView(tenantId, sub).hiddenColumns);

  function toggle(id: ColumnId) {
    setHidden((current) => {
      const next = current.includes(id) ? current.filter((item) => item !== id) : [...current, id];
      saveDeskQueueView(tenantId, sub, { hiddenColumns: next });
      return next;
    });
  }

  const visible = useMemo(
    () => COLUMNS.filter((column) => !hidden.includes(column.id)),
    [hidden],
  );

  return (
    <div className="space-y-4">
      <fieldset className="rounded-md border border-border p-3">
        <legend className="px-1 text-sm font-medium">Columns</legend>
        <div className="flex flex-wrap gap-3 text-sm">
          {COLUMNS.map((column) => (
            <label key={column.id} className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={!hidden.includes(column.id)}
                onChange={() => toggle(column.id)}
              />
              {column.label}
            </label>
          ))}
        </div>
        <p className="mt-2 text-xs text-muted-foreground">
          Saved in this browser for your tenant and subject. Not a server record.
        </p>
      </fieldset>
      {incidents.length === 0 ? (
        <p className="text-sm text-muted-foreground" data-testid="desk-empty">
          No incidents in this filter.
        </p>
      ) : (
        <div className="overflow-x-auto rounded-md border border-border">
          <table className="data-table w-full min-w-[40rem] text-left">
            <caption className="sr-only">Incident queue for the signed-in tenant</caption>
            <thead className="bg-muted">
              <tr>
                {visible.map((column) => (
                  <th key={column.id} scope="col" className="px-3 py-2 font-medium">
                    {column.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {incidents.map((incident) => {
                const sla = slaForIncident(incident.id, timers);
                const cells: Record<ColumnId, React.ReactNode> = {
                  display_id: (
                    <Link
                      className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      href={`/desk/${incident.id}`}
                    >
                      {incident.display_id}
                    </Link>
                  ),
                  state: <StatusBadge label={incident.state} />,
                  priority: <StatusBadge label={incident.priority} />,
                  sla: <span data-testid={`sla-${incident.id}`}>{sla.label}</span>,
                  summary: incident.summary,
                  updated_at: incident.updated_at ?? "—",
                };
                return (
                  <tr key={incident.id} className="border-t border-border">
                    {visible.map((column) => (
                      <td key={column.id} className="px-3 py-2 align-top">
                        {cells[column.id]}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
