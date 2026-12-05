"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";

export type SelectionChoice = {
  id: string;
  label: string;
  needsReason?: boolean;
};

export type SelectionLine = {
  displayId: string;
  ok: boolean;
  detail: string;
};

export function selectionNotice(result: { error?: string; results: SelectionLine[] }): string {
  if (result.error) {
    return result.error;
  }
  const done = result.results.filter((item) => item.ok);
  const failed = result.results.filter((item) => !item.ok);
  const parts: string[] = [];
  if (done.length) {
    parts.push(`${done.length} updated.`);
  }
  if (failed.length) {
    parts.push(failed.map((item) => `${item.displayId}: ${item.detail}`).join(" "));
  }
  return parts.join(" ") || "Nothing changed.";
}

export function SelectionBar({
  count,
  noun,
  actions,
  pending,
  notice,
  onApply,
}: {
  count: number;
  noun: string;
  actions: SelectionChoice[];
  pending: boolean;
  notice: string | null;
  onApply: (action: string, reason: string) => void;
}) {
  const [action, setAction] = useState(actions[0]?.id ?? "");
  const [reason, setReason] = useState("");
  const selected = actions.find((item) => item.id === action);
  const needsReason = Boolean(selected?.needsReason);

  return (
    <div className="space-y-2 rounded-md border border-border p-3" data-testid="selection-bar">
      <div className="flex flex-wrap items-end gap-3">
        <p className="pb-2 text-sm font-medium" data-testid="selection-count">
          {count} {noun} selected
        </p>
        <div className="space-y-1">
          <label htmlFor="selection-action" className="text-sm font-medium">
            Action
          </label>
          <Select
            id="selection-action"
            data-testid="selection-action"
            value={action}
            onChange={(event) => setAction(event.target.value)}
            className="w-52"
          >
            {actions.map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}
              </option>
            ))}
          </Select>
        </div>
        {needsReason ? (
          <div className="space-y-1">
            <label htmlFor="selection-reason" className="text-sm font-medium">
              Reason
            </label>
            <Input
              id="selection-reason"
              data-testid="selection-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              className="w-64"
            />
          </div>
        ) : null}
        <Button
          type="button"
          variant="outline"
          data-testid="selection-apply"
          disabled={pending || count === 0 || !action || (needsReason && !reason.trim())}
          onClick={() => onApply(action, reason.trim())}
        >
          {pending ? "Applying…" : "Apply"}
        </Button>
      </div>
      {notice ? (
        <p className="text-sm" role="status" data-testid="selection-notice">
          {notice}
        </p>
      ) : null}
    </div>
  );
}
