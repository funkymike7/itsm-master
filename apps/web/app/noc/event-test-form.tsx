"use client";

import { useActionState } from "react";

import { triggerClassEventAction } from "@/app/noc/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { CLASS_GROUPS, ciClassLabel } from "@/lib/cmdb";

export function EventTestForm({ defaultClass = "linux_virtual_machine" }: { defaultClass?: string }) {
  const [state, formAction, pending] = useActionState(triggerClassEventAction, null);

  return (
    <form action={formAction} className="space-y-3">
      {state?.error ? <ProblemAlert problem={state.error} /> : null}
      <div className="flex flex-wrap items-end gap-3">
      <div className="space-y-1">
        <label htmlFor="ci_class" className="text-sm font-medium">
          Class
        </label>
        <Select id="ci_class" name="ci_class" defaultValue={defaultClass} className="w-64">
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
      <Button type="submit" disabled={pending}>
        {pending ? "Triggering…" : "Trigger event"}
      </Button>
      </div>
    </form>
  );
}
