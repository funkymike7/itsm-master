"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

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

function ActionGlyph({ id }: { id: string }) {
  const stroke = {
    className: "stroke-current",
    strokeWidth: 1.5,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
  };
  if (id === "own") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <circle cx="8" cy="5.5" r="2" {...stroke} />
        <path d="M3.5 13.2c.7-2.2 2.4-3.4 4.5-3.4s3.8 1.2 4.5 3.4" {...stroke} />
      </svg>
    );
  }
  if (id === "close") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <path d="M3.5 8.4 6.4 11.2 12.5 4.8" {...stroke} />
      </svg>
    );
  }
  if (id === "acknowledge") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <path d="M1.5 8S3.8 4.5 8 4.5 14.5 8 14.5 8 12.2 11.5 8 11.5 1.5 8 1.5 8Z" {...stroke} />
        <circle cx="8" cy="8" r="1.6" {...stroke} />
      </svg>
    );
  }
  if (id === "suppress") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <path d="M6 12.5a2 2 0 0 0 4 0" {...stroke} />
        <path d="M4.2 12.2h7.6" {...stroke} />
        <path d="M5.2 12.2V8.2a2.8 2.8 0 0 1 5.6 0v4" {...stroke} />
        <path d="M3 3.5 13 12.5" {...stroke} />
      </svg>
    );
  }
  if (id === "resolve") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <circle cx="8" cy="8" r="5.25" {...stroke} />
        <path d="M5.4 8.2 7.2 10l3.5-3.8" {...stroke} />
      </svg>
    );
  }
  if (id === "cancel") {
    return (
      <svg viewBox="0 0 16 16" fill="none" aria-hidden>
        <path d="M4.5 4.5 11.5 11.5M11.5 4.5 4.5 11.5" {...stroke} />
      </svg>
    );
  }
  return null;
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
  const [armed, setArmed] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const armedChoice = actions.find((item) => item.id === armed);
  const needsReason = Boolean(armedChoice?.needsReason);
  const locked = pending || count === 0;

  useEffect(() => {
    if (count === 0) {
      setArmed(null);
      setReason("");
    }
  }, [count]);

  function press(choice: SelectionChoice) {
    if (locked) {
      return;
    }
    if (choice.needsReason && !(armed === choice.id && reason.trim())) {
      setArmed(choice.id);
      return;
    }
    onApply(choice.id, choice.needsReason ? reason.trim() : "");
    setReason("");
    setArmed(null);
  }

  return (
    <div className="space-y-2 rounded-md border border-border p-3" data-testid="selection-bar">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-sm font-medium" data-testid="selection-count">
          {count} {noun} selected
        </p>
        <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Actions">
          {actions.map((choice) => (
            <Button
              key={choice.id}
              type="button"
              variant={armed === choice.id ? "default" : "outline"}
              size="icon"
              title={choice.label}
              aria-label={choice.label}
              aria-pressed={armed === choice.id}
              data-testid={`selection-action-${choice.id}`}
              disabled={locked}
              onClick={() => press(choice)}
            >
              <ActionGlyph id={choice.id} />
            </Button>
          ))}
        </div>
        {needsReason ? (
          <div className="space-y-1">
            <label htmlFor="selection-reason" className="sr-only">
              Reason
            </label>
            <Input
              id="selection-reason"
              data-testid="selection-reason"
              value={reason}
              placeholder={`${armedChoice?.label} reason`}
              onChange={(event) => setReason(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && armedChoice) {
                  event.preventDefault();
                  press(armedChoice);
                }
              }}
              className="h-9 w-52"
            />
          </div>
        ) : null}
      </div>
      {notice ? (
        <p className="text-sm" role="status" data-testid="selection-notice">
          {notice}
        </p>
      ) : null}
    </div>
  );
}
