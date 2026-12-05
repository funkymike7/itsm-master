"use client";

import { useActionState } from "react";

import { createProblemAction } from "@/app/desk/problems/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Input, Select, Textarea } from "@/components/ui/input";
import { PROBLEM_SOURCES } from "@/lib/problem-states";

export function NewProblemForm() {
  const [state, formAction, pending] = useActionState(createProblemAction, null);

  return (
    <form action={formAction} className="space-y-4" data-testid="problem-create-form">
      {state?.error ? <ProblemAlert problem={state.error} /> : null}
      <div className="space-y-1">
        <label htmlFor="summary" className="text-sm font-medium">
          Summary
        </label>
        <Input id="summary" name="summary" required maxLength={500} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="source" className="text-sm font-medium">
            Source
          </label>
          <Select id="source" name="source" defaultValue="user">
            {PROBLEM_SOURCES.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </Select>
        </div>
        <div className="space-y-1">
          <label htmlFor="service_id" className="text-sm font-medium">
            Service id
          </label>
          <Input id="service_id" name="service_id" />
        </div>
      </div>
      <div className="space-y-1">
        <label htmlFor="configuration_item_id" className="text-sm font-medium">
          Configuration item id
        </label>
        <Input id="configuration_item_id" name="configuration_item_id" />
      </div>
      <div className="space-y-1">
        <label htmlFor="description" className="text-sm font-medium">
          Description
        </label>
        <Textarea id="description" name="description" />
      </div>
      <div className="space-y-1">
        <label htmlFor="workaround" className="text-sm font-medium">
          Workaround
        </label>
        <Textarea id="workaround" name="workaround" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="evidence" className="text-sm font-medium">
            Evidence (one line each)
          </label>
          <Textarea id="evidence" name="evidence" />
        </div>
        <div className="space-y-1">
          <label htmlFor="hypotheses" className="text-sm font-medium">
            Hypotheses (one line each)
          </label>
          <Textarea id="hypotheses" name="hypotheses" />
        </div>
      </div>
      <div className="space-y-1">
        <label htmlFor="incident_ids" className="text-sm font-medium">
          Linked incident ids (one UUID each)
        </label>
        <Textarea id="incident_ids" name="incident_ids" />
      </div>
      <Button type="submit" disabled={pending}>
        {pending ? "Creating…" : "Create problem"}
      </Button>
    </form>
  );
}
