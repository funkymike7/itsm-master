"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState, useTransition } from "react";

import { applyIncidentSelectionAction } from "@/app/desk/actions";
import { SelectionBar, selectionNotice } from "@/components/selection-actions";
import { StatusBadge } from "@/components/status-badge";
import { loadDeskQueueView, saveDeskQueueView } from "@/lib/saved-views";
import { slaForIncident, type SlaTimer } from "@/lib/sla";
import type { Incident } from "@/lib/types";

const ACTIONS = [
  { id: "own", label: "Take ownership" },
  { id: "resolve", label: "Resolve", needsReason: true },
  { id: "cancel", label: "Cancel", needsReason: true },
];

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
  const router = useRouter();
  const [hidden, setHidden] = useState<string[]>(() => loadDeskQueueView(tenantId, sub).hiddenColumns);
  const [selected, setSelected] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const selectedSet = useMemo(() => new Set(selected), [selected]);
  const allSelected = incidents.length > 0 && incidents.every((item) => selectedSet.has(item.id));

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

  function toggleRow(id: string) {
    setSelected((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );
  }

  function toggleAll() {
    setSelected(allSelected ? [] : incidents.map((item) => item.id));
  }

  function apply(action: string, reason: string) {
    const items = incidents
      .filter((item) => selectedSet.has(item.id))
      .map((item) => ({
        id: item.id,
        displayId: item.display_id,
        recordVersion: item.record_version,
      }));
    startTransition(async () => {
      const result = await applyIncidentSelectionAction({ action, reason, items });
      setNotice(selectionNotice(result));
      setSelected([]);
      router.refresh();
    });
  }

  return (
    <div className="space-y-4">
      <SelectionBar
        count={selected.length}
        noun={selected.length === 1 ? "incident" : "incidents"}
        actions={ACTIONS}
        pending={pending}
        notice={notice}
        onApply={apply}
      />
      <p className="text-xs text-muted-foreground">
        Resolve needs a reason and applies from resolution in progress. Close is on the
        incident page after it is resolved. Take ownership sets you as the assignee. Cancel
        needs a reason.
      </p>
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
                <th scope="col" className="px-3 py-2">
                  <input
                    type="checkbox"
                    aria-label="Select all incidents on this page"
                    checked={allSelected}
                    onChange={toggleAll}
                  />
                </th>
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
                  summary: (
                    <>
                      {incident.summary}
                      {incident.assignee ? (
                        <span
                          className="mt-1 block text-xs text-muted-foreground"
                          data-testid={`assignee-${incident.display_id}`}
                        >
                          Assignee {incident.assignee}
                        </span>
                      ) : null}
                    </>
                  ),
                  updated_at: incident.updated_at ?? "—",
                };
                return (
                  <tr key={incident.id} className="border-t border-border">
                    <td className="px-3 py-2 align-top">
                      <input
                        type="checkbox"
                        aria-label={`Select ${incident.display_id}`}
                        data-testid={`select-${incident.display_id}`}
                        checked={selectedSet.has(incident.id)}
                        onChange={() => toggleRow(incident.id)}
                      />
                    </td>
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
