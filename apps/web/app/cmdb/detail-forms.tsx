"use client";

import { useActionState } from "react";

import { createCmdbRelationshipAction, markCmdbItemStaleAction } from "@/app/cmdb/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { RELATIONSHIP_TYPES } from "@/lib/cmdb";
import type { CmdbItem } from "@/lib/types";

export function MarkStaleForm({
  id,
  recordVersion,
  lifecycle,
}: {
  id: string;
  recordVersion: number;
  lifecycle?: string;
}) {
  const [state, formAction, pending] = useActionState(markCmdbItemStaleAction, null);
  if (lifecycle === "stale") {
    return (
      <p className="text-sm text-muted-foreground">
        This item is already flagged stale. CIs are not deleted.
      </p>
    );
  }
  return (
    <form action={formAction} className="space-y-3" data-testid="cmdb-stale-form">
      {state?.error ? <ProblemAlert problem={state.error} /> : null}
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="record_version" value={recordVersion} />
      <p className="text-sm text-muted-foreground">
        PATCH lifecycle=stale. DELETE is not allowed.
      </p>
      <Button type="submit" variant="outline" disabled={pending}>
        {pending ? "Flagging…" : "Flag stale"}
      </Button>
    </form>
  );
}

export function AddRelationshipForm({
  fromItemId,
  items,
}: {
  fromItemId: string;
  items: CmdbItem[];
}) {
  const [state, formAction, pending] = useActionState(createCmdbRelationshipAction, null);
  const peers = items.filter((item) => item.id !== fromItemId);
  if (peers.length === 0) {
    return (
      <p className="text-sm text-muted-foreground" data-testid="cmdb-rel-empty">
        No other configuration items in this tenant to relate to.
      </p>
    );
  }
  return (
    <form action={formAction} className="space-y-3" data-testid="cmdb-rel-form">
      {state?.error ? <ProblemAlert problem={state.error} /> : null}
      <input type="hidden" name="from_item_id" value={fromItemId} />
      <div className="space-y-1">
        <label htmlFor="rel_type" className="text-sm font-medium">
          Type
        </label>
        <Select id="rel_type" name="rel_type" required defaultValue="depends_on">
          {RELATIONSHIP_TYPES.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </Select>
      </div>
      <div className="space-y-1">
        <label htmlFor="to_item_id" className="text-sm font-medium">
          To item
        </label>
        <Select id="to_item_id" name="to_item_id" required defaultValue={peers[0]?.id}>
          {peers.map((item) => (
            <option key={item.id} value={item.id}>
              {item.display_id} {item.name}
            </option>
          ))}
        </Select>
      </div>
      <Button type="submit" disabled={pending}>
        {pending ? "Adding…" : "Add relationship"}
      </Button>
    </form>
  );
}
