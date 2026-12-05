"use client";

import { useActionState } from "react";

import {
  diagnoseConnectorAction,
  diagnoseTargetAction,
  evaluatePolicyAction,
  publishFormAction,
  putTenantSettingAction,
  testConnectorAction,
  testFormAction,
  type AdminActionState,
} from "@/app/admin/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { LAB_POLICY_EVALUATE_EXAMPLE } from "@/lib/json-object";

function ResultBlock({ state }: { state: AdminActionState }) {
  if (!state) {
    return null;
  }
  if (state.error) {
    return <ProblemAlert problem={state.error} />;
  }
  if (state.result === undefined) {
    return null;
  }
  return (
    <pre className="overflow-x-auto rounded-md border border-border bg-muted p-3 font-mono text-xs">
      {JSON.stringify(state.result, null, 2)}
    </pre>
  );
}

export function TenantSettingForm({ tenantId }: { tenantId: string }) {
  const [state, formAction, pending] = useActionState(putTenantSettingAction, null);
  return (
    <form action={formAction} className="space-y-3">
      <input type="hidden" name="id" value={tenantId} />
      <p className="text-sm text-muted-foreground">
        PUT /api/v1/tenants/settings/{"{key}"}. There is no list-settings GET. Tenant is not a form
        field. Writes are audited.
      </p>
      <div className="space-y-1">
        <label htmlFor="setting-key" className="text-sm font-medium">
          Key
        </label>
        <Input id="setting-key" name="key" required defaultValue="display_timezone" />
      </div>
      <div className="space-y-1">
        <label htmlFor="setting-value" className="text-sm font-medium">
          Value (JSON object)
        </label>
        <Textarea
          id="setting-value"
          name="value"
          required
          defaultValue='{"timezone": "America/Phoenix"}'
        />
      </div>
      <Button type="submit" disabled={pending}>
        {pending ? "Saving…" : "Save setting"}
      </Button>
      <ResultBlock state={state} />
    </form>
  );
}

export function ConnectorTestForm({ connectorId }: { connectorId: string }) {
  const [state, formAction, pending] = useActionState(testConnectorAction, null);
  return (
    <form action={formAction} className="space-y-3">
      <input type="hidden" name="id" value={connectorId} />
      <p className="text-sm text-muted-foreground">
        Test-connection is not execute authorization. It does not call the executions API and does
        not mutate a managed target.
      </p>
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Testing…" : "Test connection"}
      </Button>
      <ResultBlock state={state} />
    </form>
  );
}

export function ConnectorDiagnosticsForm({ connectorId }: { connectorId: string }) {
  const [state, formAction, pending] = useActionState(diagnoseConnectorAction, null);
  return (
    <form action={formAction} className="space-y-3">
      <input type="hidden" name="id" value={connectorId} />
      <p className="text-sm text-muted-foreground">
        R0 diagnostics for an inventory target_id. This is not execute authorization. Live-read
        flags stay unset in the default lab.
      </p>
      <div className="space-y-1">
        <label htmlFor="diag-target-id" className="text-sm font-medium">
          Inventory target_id
        </label>
        <Input id="diag-target-id" name="target_id" required defaultValue="ci-lab-workload" />
      </div>
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Collecting…" : "Collect diagnostics"}
      </Button>
      <ResultBlock state={state} />
    </form>
  );
}

export function TargetDiagnosticsForm({ targetUuid }: { targetUuid: string }) {
  const [state, formAction, pending] = useActionState(diagnoseTargetAction, null);
  return (
    <form action={formAction} className="space-y-3">
      <input type="hidden" name="id" value={targetUuid} />
      <p className="text-sm text-muted-foreground">
        R0 diagnostics for this listed inventory row. This is not execute authorization. This page
        does not create live targets.
      </p>
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Collecting…" : "Collect diagnostics"}
      </Button>
      <ResultBlock state={state} />
    </form>
  );
}

export function PolicyEvaluateForm({
  policyId,
  policyVersion,
}: {
  policyId: string;
  policyVersion?: number | null;
}) {
  const [state, formAction, pending] = useActionState(evaluatePolicyAction, null);
  return (
    <form action={formAction} className="space-y-3">
      <input type="hidden" name="policy_id" value={policyId} />
      <p className="text-sm text-muted-foreground">
        Dry-run evaluate against the bound policy revision. This is not silent execute and is not
        execute authorization. Tenant is stripped from the JSON if present.
      </p>
      <div className="space-y-1">
        <label htmlFor="policy-version" className="text-sm font-medium">
          Policy version (optional pin)
        </label>
        <Input
          id="policy-version"
          name="policy_version"
          defaultValue={policyVersion != null ? String(policyVersion) : ""}
        />
      </div>
      <div className="space-y-1">
        <label htmlFor="policy-input" className="text-sm font-medium">
          Lab JSON input
        </label>
        <Textarea id="policy-input" name="input" required defaultValue={LAB_POLICY_EVALUATE_EXAMPLE} />
      </div>
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Evaluating…" : "Dry-run evaluate"}
      </Button>
      <ResultBlock state={state} />
    </form>
  );
}

export function FormPublishForm({
  offeringId,
  revision,
}: {
  offeringId: string;
  revision: number;
}) {
  const [state, formAction, pending] = useActionState(publishFormAction, null);
  return (
    <form action={formAction} className="space-y-3">
      <input type="hidden" name="offering_id" value={offeringId} />
      <input type="hidden" name="revision" value={String(revision)} />
      <p className="text-sm text-muted-foreground">
        Publish this draft. The API rejects executable expressions and remote $ref. Publication is
        not execute authorization.
      </p>
      <Button type="submit" disabled={pending}>
        {pending ? "Publishing…" : "Publish revision"}
      </Button>
      <ResultBlock state={state} />
    </form>
  );
}

export function FormTestForm({
  offeringId,
  revision,
}: {
  offeringId: string;
  revision: number;
}) {
  const [state, formAction, pending] = useActionState(testFormAction, null);
  return (
    <form action={formAction} className="space-y-3">
      <input type="hidden" name="offering_id" value={offeringId} />
      <input type="hidden" name="revision" value={String(revision)} />
      <p className="text-sm text-muted-foreground">
        Validate a sample payload without creating a request. No form JavaScript. Tenant is not a
        field.
      </p>
      <div className="space-y-1">
        <label htmlFor="form-values" className="text-sm font-medium">
          Sample form_values (JSON object)
        </label>
        <Textarea id="form-values" name="form_values" defaultValue="{}" />
      </div>
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Testing…" : "Test sample"}
      </Button>
      <ResultBlock state={state} />
    </form>
  );
}
