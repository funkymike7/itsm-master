"use client";

import { useActionState, useMemo, useState } from "react";

import {
  linkIncidentAction,
  transitionProblemAction,
  updateProblemAction,
} from "@/app/desk/problems/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Input, Select, Textarea } from "@/components/ui/input";
import {
  listToLines,
  nextProblemStates,
  problemTransitionNeedsCause,
  problemTransitionNeedsReason,
} from "@/lib/problem-states";
import type { ProblemRecord } from "@/lib/types";

export function EditProblemForm({ problem }: { problem: ProblemRecord }) {
  const [formState, formAction, pending] = useActionState(updateProblemAction, null);

  return (
    <form action={formAction} className="space-y-3" data-testid="problem-edit-form">
      {formState?.error ? <ProblemAlert problem={formState.error} /> : null}
      <input type="hidden" name="id" value={problem.id} />
      <input type="hidden" name="record_version" value={problem.record_version} />
      <div className="space-y-1">
        <label htmlFor="summary" className="text-sm font-medium">
          Summary
        </label>
        <Input id="summary" name="summary" required maxLength={500} defaultValue={problem.summary} />
      </div>
      <div className="space-y-1">
        <label htmlFor="description" className="text-sm font-medium">
          Description
        </label>
        <Textarea id="description" name="description" defaultValue={problem.description ?? ""} />
      </div>
      <div className="space-y-1">
        <label htmlFor="service_id" className="text-sm font-medium">
          Service id
        </label>
        <Input id="service_id" name="service_id" defaultValue={problem.service_id ?? ""} />
      </div>
      <div className="space-y-1">
        <label htmlFor="configuration_item_id" className="text-sm font-medium">
          Configuration item id
        </label>
        <Input
          id="configuration_item_id"
          name="configuration_item_id"
          defaultValue={problem.configuration_item_id ?? ""}
        />
      </div>
      <div className="space-y-1">
        <label htmlFor="workaround" className="text-sm font-medium">
          Workaround
        </label>
        <Textarea id="workaround" name="workaround" defaultValue={problem.workaround ?? ""} />
      </div>
      <div className="space-y-1">
        <label htmlFor="confirmed_cause" className="text-sm font-medium">
          Confirmed cause
        </label>
        <Textarea
          id="confirmed_cause"
          name="confirmed_cause"
          defaultValue={problem.confirmed_cause ?? ""}
        />
      </div>
      <div className="space-y-1">
        <label htmlFor="evidence" className="text-sm font-medium">
          Evidence (one line each)
        </label>
        <Textarea id="evidence" name="evidence" defaultValue={listToLines(problem.evidence)} />
      </div>
      <div className="space-y-1">
        <label htmlFor="hypotheses" className="text-sm font-medium">
          Hypotheses (one line each)
        </label>
        <Textarea id="hypotheses" name="hypotheses" defaultValue={listToLines(problem.hypotheses)} />
      </div>
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Saving…" : "Save problem"}
      </Button>
    </form>
  );
}

export function ProblemTransitionForm({
  id,
  state,
  confirmedCause,
}: {
  id: string;
  state: string;
  confirmedCause?: string | null;
}) {
  const options = useMemo(() => nextProblemStates(state), [state]);
  const [target, setTarget] = useState(options[0] ?? "");
  const [formState, formAction, pending] = useActionState(transitionProblemAction, null);
  const needsReason = target ? problemTransitionNeedsReason(state, target) : false;
  const needsCause = target ? problemTransitionNeedsCause(target, confirmedCause) : false;

  if (options.length === 0) {
    return <p className="text-sm text-muted-foreground">No further transitions from {state}.</p>;
  }

  return (
    <form action={formAction} className="space-y-3" data-testid="problem-transition-form">
      {formState?.error ? <ProblemAlert problem={formState.error} /> : null}
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="current_state" value={state} />
      <input type="hidden" name="existing_cause" value={confirmedCause ?? ""} />
      <div className="space-y-1">
        <label htmlFor="to" className="text-sm font-medium">
          Next state
        </label>
        <Select id="to" name="to" value={target} onChange={(event) => setTarget(event.target.value)}>
          {options.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </Select>
      </div>
      <div className="space-y-1">
        <label htmlFor="reason" className="text-sm font-medium">
          Reason {needsReason ? "(required)" : "(optional)"}
        </label>
        <Input id="reason" name="reason" required={needsReason} />
      </div>
      {needsCause ? (
        <div className="space-y-1">
          <label htmlFor="transition-cause" className="text-sm font-medium">
            Confirmed cause (required)
          </label>
          <Textarea id="transition-cause" name="confirmed_cause" required />
        </div>
      ) : null}
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Updating…" : "Transition"}
      </Button>
    </form>
  );
}

export function LinkIncidentForm({ id }: { id: string }) {
  const [formState, formAction, pending] = useActionState(linkIncidentAction, null);

  return (
    <form action={formAction} className="space-y-3" data-testid="problem-link-form">
      {formState?.error ? <ProblemAlert problem={formState.error} /> : null}
      <input type="hidden" name="id" value={id} />
      <div className="space-y-1">
        <label htmlFor="incident_id" className="text-sm font-medium">
          Incident id
        </label>
        <Input id="incident_id" name="incident_id" required />
      </div>
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Linking…" : "Link incident"}
      </Button>
    </form>
  );
}
