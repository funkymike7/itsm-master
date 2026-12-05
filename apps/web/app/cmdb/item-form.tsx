"use client";

import { useActionState } from "react";

import {
  createCmdbItemAction,
  updateCmdbItemAction,
  type CmdbItemFormState,
} from "@/app/cmdb/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import {
  CLASS_GROUPS,
  ITEM_SOURCES,
  LIFECYCLES,
  RECONCILIATION_STATUSES,
  ciClassLabel,
} from "@/lib/cmdb";
import type { CmdbItem } from "@/lib/types";

function fieldValue(
  state: CmdbItemFormState | null,
  item: CmdbItem | undefined,
  key: keyof NonNullable<CmdbItemFormState["values"]>,
  fallback: string,
): string {
  const fromState = state?.values?.[key];
  if (fromState !== undefined && fromState !== "") {
    return fromState;
  }
  const fromItem = item?.[key as keyof CmdbItem];
  if (fromItem !== undefined && fromItem !== null && fromItem !== "") {
    return String(fromItem);
  }
  return fallback;
}

export function CmdbItemForm({ item }: { item?: CmdbItem }) {
  const action = item ? updateCmdbItemAction : createCmdbItemAction;
  const [state, formAction, pending] = useActionState(action, null);
  const formKey = state?.values
    ? `retry-${state.values.external_id}-${state.values.name}`
    : (item?.id ?? "create");

  return (
    <form
      key={formKey}
      action={formAction}
      className="space-y-4"
      data-testid="cmdb-item-form"
    >
      {state?.error ? <ProblemAlert problem={state.error} /> : null}
      {item ? (
        <>
          <input type="hidden" name="id" value={item.id} />
          <input type="hidden" name="record_version" value={item.record_version} />
        </>
      ) : null}
      <div className="space-y-1">
        <label htmlFor="name" className="text-sm font-medium">
          Name
        </label>
        <Input
          id="name"
          name="name"
          required
          maxLength={200}
          defaultValue={fieldValue(state, item, "name", "")}
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="ci_class" className="text-sm font-medium">
            Class
          </label>
          <Select
            id="ci_class"
            name="ci_class"
            required
            defaultValue={fieldValue(state, item, "ci_class", "host")}
          >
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
        <div className="space-y-1">
          <label htmlFor="lifecycle" className="text-sm font-medium">
            Lifecycle
          </label>
          <Select
            id="lifecycle"
            name="lifecycle"
            required
            defaultValue={fieldValue(state, item, "lifecycle", "in_service")}
          >
            {LIFECYCLES.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </Select>
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="source" className="text-sm font-medium">
            Source
          </label>
          <Select
            id="source"
            name="source"
            required
            defaultValue={fieldValue(state, item, "source", "manual")}
          >
            {ITEM_SOURCES.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </Select>
        </div>
        <div className="space-y-1">
          <label htmlFor="external_id" className="text-sm font-medium">
            External id
          </label>
          <Input
            id="external_id"
            name="external_id"
            required
            maxLength={200}
            defaultValue={fieldValue(state, item, "external_id", "")}
            autoComplete="off"
          />
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="environment" className="text-sm font-medium">
            Environment
          </label>
          <Input
            id="environment"
            name="environment"
            maxLength={100}
            defaultValue={fieldValue(state, item, "environment", "")}
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="owner" className="text-sm font-medium">
            Owner
          </label>
          <Input
            id="owner"
            name="owner"
            maxLength={200}
            defaultValue={fieldValue(state, item, "owner", "")}
          />
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="space-y-1">
          <label htmlFor="version" className="text-sm font-medium">
            Version
          </label>
          <Input
            id="version"
            name="version"
            maxLength={100}
            defaultValue={fieldValue(state, item, "version", "")}
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="confidence" className="text-sm font-medium">
            Confidence
          </label>
          <Input
            id="confidence"
            name="confidence"
            type="number"
            min={0}
            max={1}
            step="0.1"
            defaultValue={fieldValue(state, item, "confidence", "1")}
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="reconciliation_status" className="text-sm font-medium">
            Reconciliation
          </label>
          <Select
            id="reconciliation_status"
            name="reconciliation_status"
            required
            defaultValue={fieldValue(state, item, "reconciliation_status", "ok")}
          >
            {RECONCILIATION_STATUSES.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </Select>
        </div>
      </div>
      <p className="text-xs text-muted-foreground">
        Tenant is not a form field. Duplicate source plus external id is a conflict.
      </p>
      <Button type="submit" disabled={pending} data-testid="cmdb-item-submit">
        {pending ? (item ? "Saving…" : "Creating…") : item ? "Save item" : "Create item"}
      </Button>
    </form>
  );
}
