"use client";

import { useActionState } from "react";

import { createIncidentAction } from "@/app/desk/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Input, Select, Textarea } from "@/components/ui/input";

const IMPACTS = ["enterprise", "multiple_services", "department", "individual"];
const URGENCIES = ["critical", "high", "medium", "low"];

export function NewIncidentForm() {
  const [state, formAction, pending] = useActionState(createIncidentAction, null);

  return (
    <form action={formAction} className="space-y-4">
      {state?.error ? <ProblemAlert problem={state.error} /> : null}
      <div className="space-y-1">
        <label htmlFor="summary" className="text-sm font-medium">
          Summary
        </label>
        <Input id="summary" name="summary" required maxLength={500} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="impact" className="text-sm font-medium">
            Impact
          </label>
          <Select id="impact" name="impact" required defaultValue="department">
            {IMPACTS.map((value) => (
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
          <Select id="urgency" name="urgency" required defaultValue="medium">
            {URGENCIES.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </Select>
        </div>
      </div>
      <div className="space-y-1">
        <label htmlFor="description" className="text-sm font-medium">
          Description
        </label>
        <Textarea id="description" name="description" />
      </div>
      <Button type="submit" disabled={pending}>
        {pending ? "Creating…" : "Create"}
      </Button>
    </form>
  );
}
