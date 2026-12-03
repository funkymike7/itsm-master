"use client";

import { useActionState } from "react";

import {
  assignIncidentAction,
  declareMajorAction,
  standDownMajorAction,
  transitionIncidentAction,
} from "@/app/desk/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { nextStates, transitionNeedsReason } from "@/lib/transitions";
import { useMemo, useState } from "react";

export function TransitionForm({
  id,
  state,
  recordVersion,
}: {
  id: string;
  state: string;
  recordVersion: number;
}) {
  const [target, setTarget] = useState(nextStates(state)[0] ?? "");
  const [formState, formAction, pending] = useActionState(transitionIncidentAction, null);
  const options = useMemo(() => nextStates(state), [state]);
  const needsReason = target ? transitionNeedsReason(state, target) : false;

  if (options.length === 0) {
    return <p className="text-sm text-muted-foreground">No further transitions from {state}.</p>;
  }

  return (
    <form action={formAction} className="space-y-3">
      {formState?.error ? <ProblemAlert problem={formState.error} /> : null}
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="record_version" value={recordVersion} />
      <input type="hidden" name="current_state" value={state} />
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

export function AssignForm({
  id,
  recordVersion,
  assignee,
  assignmentGroup,
}: {
  id: string;
  recordVersion: number;
  assignee?: string | null;
  assignmentGroup?: string | null;
}) {
  const [formState, formAction, pending] = useActionState(assignIncidentAction, null);
  return (
    <form action={formAction} className="space-y-3">
      {formState?.error ? <ProblemAlert problem={formState.error} /> : null}
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="record_version" value={recordVersion} />
      <div className="space-y-1">
        <label htmlFor="assignee" className="text-sm font-medium">
          Assignee
        </label>
        <Input id="assignee" name="assignee" defaultValue={assignee ?? ""} />
      </div>
      <div className="space-y-1">
        <label htmlFor="assignment_group" className="text-sm font-medium">
          Assignment group
        </label>
        <Input
          id="assignment_group"
          name="assignment_group"
          defaultValue={assignmentGroup ?? ""}
        />
      </div>
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Saving…" : "Save assignment"}
      </Button>
    </form>
  );
}

export function MajorForms({
  id,
  overlayStatus,
}: {
  id: string;
  overlayStatus: string | null;
}) {
  const [declareState, declareAction, declarePending] = useActionState(declareMajorAction, null);
  const [standState, standAction, standPending] = useActionState(standDownMajorAction, null);

  return (
    <div className="space-y-6">
      <p className="text-sm text-muted-foreground">
        Major overlay does not change priority and is not execution authorization.
      </p>
      {overlayStatus && overlayStatus !== "stand_down" ? (
        <form action={standAction} className="space-y-3">
          {standState?.error ? <ProblemAlert problem={standState.error} /> : null}
          <input type="hidden" name="id" value={id} />
          <div className="space-y-1">
            <label htmlFor="stand-reason" className="text-sm font-medium">
              Stand-down reason
            </label>
            <Input id="stand-reason" name="reason" required />
          </div>
          <Button type="submit" disabled={standPending} variant="outline">
            {standPending ? "Standing down…" : "Stand down"}
          </Button>
        </form>
      ) : (
        <form action={declareAction} className="space-y-3">
          {declareState?.error ? <ProblemAlert problem={declareState.error} /> : null}
          <input type="hidden" name="id" value={id} />
          <div className="space-y-1">
            <label htmlFor="communications_cadence" className="text-sm font-medium">
              Communications cadence
            </label>
            <Select id="communications_cadence" name="communications_cadence" defaultValue="1h">
              {["15m", "30m", "1h", "2h", "4h"].map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </Select>
          </div>
          <div className="space-y-1">
            <label htmlFor="commander" className="text-sm font-medium">
              Commander (optional)
            </label>
            <Input id="commander" name="commander" />
          </div>
          <Button type="submit" disabled={declarePending} variant="outline">
            {declarePending ? "Declaring…" : "Declare major overlay"}
          </Button>
        </form>
      )}
    </div>
  );
}
