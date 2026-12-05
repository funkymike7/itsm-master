"use client";

import { useActionState, useMemo, useState } from "react";

import { linkChangeIncidentAction, transitionChangeAction } from "@/app/desk/changes/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Input, Select, Textarea } from "@/components/ui/input";
import {
  changeTransitionNeedsReason,
  changeTransitionNeedsReview,
  nextChangeStates,
} from "@/lib/change-transitions";

export function ChangeTransitionForm({
  id,
  state,
  changeType,
  changeModel,
}: {
  id: string;
  state: string;
  changeType: string;
  changeModel?: string | null;
}) {
  const options = useMemo(
    () => nextChangeStates(state, { changeType, changeModel }),
    [state, changeType, changeModel],
  );
  const [target, setTarget] = useState(options[0] ?? "");
  const [formState, formAction, pending] = useActionState(transitionChangeAction, null);
  const needsReason = target ? changeTransitionNeedsReason(target) : false;
  const needsReview = target ? changeTransitionNeedsReview(target) : false;

  if (options.length === 0) {
    return <p className="text-sm text-muted-foreground">No further transitions from {state}.</p>;
  }

  return (
    <form action={formAction} className="space-y-3" data-testid="change-transition-form">
      {formState?.error ? <ProblemAlert problem={formState.error} /> : null}
      <input type="hidden" name="id" value={id} />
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
      {needsReview ? (
        <div className="space-y-1">
          <label htmlFor="post_implementation_review" className="text-sm font-medium">
            Post-implementation review (required)
          </label>
          <Textarea id="post_implementation_review" name="post_implementation_review" required />
        </div>
      ) : null}
      <p className="text-xs text-muted-foreground">
        Urgency never bypasses authorization. Normal and emergency stay in awaiting_approval.
      </p>
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Updating…" : "Transition"}
      </Button>
    </form>
  );
}

export function LinkIncidentForm({ id }: { id: string }) {
  const [formState, formAction, pending] = useActionState(linkChangeIncidentAction, null);
  return (
    <form action={formAction} className="space-y-3" data-testid="change-link-incident-form">
      {formState?.error ? <ProblemAlert problem={formState.error} /> : null}
      <input type="hidden" name="id" value={id} />
      <div className="space-y-1">
        <label htmlFor="incident_id" className="text-sm font-medium">
          Incident id
        </label>
        <Input id="incident_id" name="incident_id" required autoComplete="off" />
      </div>
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Linking…" : "Link incident"}
      </Button>
    </form>
  );
}
