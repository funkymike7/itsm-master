"use client";

import { useActionState, useState } from "react";

import { createChangeAction, updateChangeAction } from "@/app/desk/changes/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Input, Select, Textarea } from "@/components/ui/input";
import {
  CHANGE_IMPACT,
  CHANGE_RISK,
  CHANGE_TYPES,
  CHANGE_URGENCY,
  standardRequiresModel,
} from "@/lib/change-transitions";
import type { ChangeRecord } from "@/lib/types";

function toDatetimeLocal(iso: string | null | undefined): string {
  if (!iso) {
    return "";
  }
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return "";
  }
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())}T${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`;
}

function joinList(values: string[] | undefined): string {
  return values?.length ? values.join(", ") : "";
}

export function ChangeRecordForm({
  mode,
  record,
}: {
  mode: "create" | "edit";
  record?: ChangeRecord;
}) {
  const action = mode === "create" ? createChangeAction : updateChangeAction;
  const [state, formAction, pending] = useActionState(action, null);
  const [changeType, setChangeType] = useState(record?.change_type ?? "normal");
  const modelRequired = standardRequiresModel(changeType);

  return (
    <form action={formAction} className="space-y-4" data-testid={`change-${mode}-form`}>
      {state?.error ? <ProblemAlert problem={state.error} /> : null}
      {mode === "edit" && record ? (
        <>
          <input type="hidden" name="id" value={record.id} />
          <input type="hidden" name="record_version" value={record.record_version} />
        </>
      ) : null}
      <div className="space-y-1">
        <label htmlFor="summary" className="text-sm font-medium">
          Summary
        </label>
        <Input
          id="summary"
          name="summary"
          required
          maxLength={500}
          defaultValue={record?.summary ?? ""}
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor={mode === "edit" ? "change_type_display" : "change_type"} className="text-sm font-medium">
            Change type
          </label>
          {mode === "edit" ? (
            <>
              <Input id="change_type_display" value={changeType} disabled readOnly />
              <input type="hidden" name="change_type" value={changeType} />
              <p className="text-xs text-muted-foreground">
                Type is set at create. PATCH cannot change it.
              </p>
            </>
          ) : (
            <Select
              id="change_type"
              name="change_type"
              required
              value={changeType}
              onChange={(event) => setChangeType(event.target.value)}
            >
              {CHANGE_TYPES.map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </Select>
          )}
        </div>
        <div className="space-y-1">
          <label htmlFor="change_model" className="text-sm font-medium">
            Change model {modelRequired ? "(required for standard)" : "(optional)"}
          </label>
          <Input
            id="change_model"
            name="change_model"
            required={modelRequired}
            defaultValue={record?.change_model ?? ""}
            autoComplete="off"
          />
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="space-y-1">
          <label htmlFor="risk" className="text-sm font-medium">
            Risk
          </label>
          <Select id="risk" name="risk" defaultValue={record?.risk ?? "medium"}>
            {CHANGE_RISK.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </Select>
        </div>
        <div className="space-y-1">
          <label htmlFor="impact" className="text-sm font-medium">
            Impact
          </label>
          <Select id="impact" name="impact" defaultValue={record?.impact ?? "medium"}>
            {CHANGE_IMPACT.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </Select>
        </div>
        <div className="space-y-1">
          <label htmlFor="urgency" className="text-sm font-medium">
            Urgency
          </label>
          <Select id="urgency" name="urgency" defaultValue={record?.urgency ?? "medium"}>
            {CHANGE_URGENCY.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </Select>
          <p className="text-xs text-muted-foreground">Urgency never bypasses authorization.</p>
        </div>
      </div>
      <div className="space-y-1">
        <label htmlFor="description" className="text-sm font-medium">
          Description
        </label>
        <Textarea id="description" name="description" defaultValue={record?.description ?? ""} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="service_id" className="text-sm font-medium">
            Service id
          </label>
          <Input
            id="service_id"
            name="service_id"
            defaultValue={record?.service_id ?? ""}
            autoComplete="off"
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="incident_ids" className="text-sm font-medium">
            Linked incident ids
          </label>
          <Input
            id="incident_ids"
            name="incident_ids"
            autoComplete="off"
            placeholder="UUID, UUID"
            disabled={mode === "edit"}
          />
          {mode === "edit" ? (
            <p className="text-xs text-muted-foreground">
              Link incidents from the change detail form.
            </p>
          ) : (
            <p className="text-xs text-muted-foreground">Comma-separated same-tenant UUIDs.</p>
          )}
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="affected_services" className="text-sm font-medium">
            Affected services
          </label>
          <Textarea
            id="affected_services"
            name="affected_services"
            defaultValue={joinList(record?.affected_services)}
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="affected_cis" className="text-sm font-medium">
            Affected CIs
          </label>
          <Textarea
            id="affected_cis"
            name="affected_cis"
            defaultValue={joinList(record?.affected_cis)}
          />
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="window_start" className="text-sm font-medium">
            Window start
          </label>
          <Input
            id="window_start"
            name="window_start"
            type="datetime-local"
            defaultValue={toDatetimeLocal(record?.window_start)}
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="window_end" className="text-sm font-medium">
            Window end
          </label>
          <Input
            id="window_end"
            name="window_end"
            type="datetime-local"
            defaultValue={toDatetimeLocal(record?.window_end)}
          />
        </div>
      </div>
      <div className="space-y-1">
        <label htmlFor="implementation_plan" className="text-sm font-medium">
          Implementation plan
        </label>
        <Textarea
          id="implementation_plan"
          name="implementation_plan"
          defaultValue={record?.implementation_plan ?? ""}
        />
      </div>
      <div className="space-y-1">
        <label htmlFor="test_plan" className="text-sm font-medium">
          Test plan
        </label>
        <Textarea id="test_plan" name="test_plan" defaultValue={record?.test_plan ?? ""} />
      </div>
      <div className="space-y-1">
        <label htmlFor="recovery_plan" className="text-sm font-medium">
          Recovery plan
        </label>
        <Textarea
          id="recovery_plan"
          name="recovery_plan"
          defaultValue={record?.recovery_plan ?? ""}
        />
      </div>
      <p className="text-xs text-muted-foreground">
        Tenant is not a form field. This form does not call the executions API.
      </p>
      <Button type="submit" disabled={pending}>
        {pending ? (mode === "create" ? "Creating…" : "Saving…") : mode === "create" ? "Create change" : "Save change"}
      </Button>
    </form>
  );
}
