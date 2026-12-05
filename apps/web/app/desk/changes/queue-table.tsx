import Link from "next/link";

import { StatusBadge } from "@/components/status-badge";
import type { ChangeRecord } from "@/lib/types";

export function ChangeQueueTable({ changes }: { changes: ChangeRecord[] }) {
  if (changes.length === 0) {
    return (
      <p className="text-sm text-muted-foreground" data-testid="changes-empty">
        No changes in this filter.
      </p>
    );
  }

  return (
    <div className="overflow-x-auto rounded-md border border-border">
      <table className="data-table w-full min-w-[40rem] text-left" data-testid="changes-queue">
        <caption className="sr-only">Change queue for the signed-in tenant</caption>
        <thead>
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">
              ID
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Type
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              State
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Risk
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Summary
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Updated
            </th>
          </tr>
        </thead>
        <tbody>
          {changes.map((item) => (
            <tr key={item.id} className="border-t border-border">
              <td className="px-3 py-2">
                <Link
                  className="font-mono text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  href={`/desk/changes/${item.id}`}
                >
                  {item.display_id}
                </Link>
              </td>
              <td className="px-3 py-2">
                <StatusBadge label={item.change_type} />
              </td>
              <td className="px-3 py-2">
                <StatusBadge label={item.state} />
              </td>
              <td className="px-3 py-2">
                <StatusBadge label={item.risk ?? "unknown"} />
              </td>
              <td className="px-3 py-2">{item.summary}</td>
              <td className="px-3 py-2 font-mono text-sm">{item.updated_at ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
