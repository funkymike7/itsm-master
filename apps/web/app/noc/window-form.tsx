"use client";

import { useActionState } from "react";

import { createWindowAction } from "@/app/noc/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";

export function WindowForm() {
  const [state, formAction, pending] = useActionState(createWindowAction, null);

  return (
    <form action={formAction} className="space-y-3">
      {state?.error ? <ProblemAlert problem={state.error} /> : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="scope_type" className="text-sm font-medium">
            Scope type
          </label>
          <Select id="scope_type" name="scope_type" defaultValue="ci">
            <option value="ci">ci</option>
            <option value="service">service</option>
          </Select>
        </div>
        <div className="space-y-1">
          <label htmlFor="scope_id" className="text-sm font-medium">
            Scope id
          </label>
          <Input id="scope_id" name="scope_id" required />
        </div>
        <div className="space-y-1">
          <label htmlFor="starts_at" className="text-sm font-medium">
            Starts at
          </label>
          <Input id="starts_at" name="starts_at" type="datetime-local" required />
        </div>
        <div className="space-y-1">
          <label htmlFor="ends_at" className="text-sm font-medium">
            Ends at
          </label>
          <Input id="ends_at" name="ends_at" type="datetime-local" required />
        </div>
      </div>
      <div className="space-y-1">
        <label htmlFor="reason" className="text-sm font-medium">
          Reason
        </label>
        <Input id="reason" name="reason" />
      </div>
      <Button type="submit" disabled={pending} variant="outline">
        {pending ? "Creating…" : "Create window"}
      </Button>
    </form>
  );
}
