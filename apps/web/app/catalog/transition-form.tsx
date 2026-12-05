"use client";

import { useActionState, useMemo, useState } from "react";

import { transitionRequestAction } from "@/app/catalog/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import {
  nextRequestStates,
  requestTransitionNeedsReason,
} from "@/lib/request-transitions";

export function RequestTransitionForm({
  id,
  state,
  requiresApproval,
}: {
  id: string;
  state: string;
  requiresApproval: boolean;
}) {
  const options = useMemo(
    () => nextRequestStates(state, requiresApproval),
    [state, requiresApproval],
  );
  const [target, setTarget] = useState(options[0] ?? "");
  const [formState, formAction, pending] = useActionState(transitionRequestAction, null);
  const needsReason = target ? requestTransitionNeedsReason(target) : false;

  if (options.length === 0) {
    return <p className="text-sm text-muted-foreground">No further transitions from {state}.</p>;
  }

  return (
    <form action={formAction} className="space-y-3">
      {formState?.error ? <ProblemAlert problem={formState.error} /> : null}
      <input type="hidden" name="id" value={id} />
      <div className="space-y-1">
        <label htmlFor="to" className="text-sm font-medium">
          Next state
        </label>
        <Select
          id="to"
          name="to"
          value={target}
          onChange={(event) => setTarget(event.target.value)}
        >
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
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Updating…" : "Transition"}
      </Button>
    </form>
  );
}
