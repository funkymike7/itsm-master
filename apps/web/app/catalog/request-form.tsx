"use client";

import { useActionState } from "react";

import { createRequestAction } from "@/app/catalog/actions";
import { ProblemAlert } from "@/components/problem-alert";
import { Button } from "@/components/ui/button";
import { Input, Select, Textarea } from "@/components/ui/input";
import type { CatalogFormField } from "@/lib/catalog-form";

export function CatalogRequestForm({
  offeringId,
  offeringName,
  requiresEntitlement,
  fields,
}: {
  offeringId: string;
  offeringName: string;
  requiresEntitlement: boolean;
  fields: CatalogFormField[];
}) {
  const [state, formAction, pending] = useActionState(createRequestAction, null);

  return (
    <form action={formAction} className="space-y-4">
      {state?.error ? <ProblemAlert problem={state.error} /> : null}
      <input type="hidden" name="offering_id" value={offeringId} />
      <div className="space-y-1">
        <label htmlFor="summary" className="text-sm font-medium">
          Summary
        </label>
        <Input
          id="summary"
          name="summary"
          required
          maxLength={500}
          defaultValue={`Request ${offeringName}`}
        />
      </div>
      {requiresEntitlement ? (
        <div className="space-y-1">
          <label htmlFor="entitlement" className="text-sm font-medium">
            Entitlement
          </label>
          <Input id="entitlement" name="entitlement" required autoComplete="off" />
          <p className="text-xs text-muted-foreground">
            Sensitive offerings require an explicit entitlement. Tenant is not a form field.
          </p>
        </div>
      ) : null}
      {fields.map((field) => (
        <CatalogFieldInput key={field.name} field={field} />
      ))}
      <Button type="submit" disabled={pending}>
        {pending ? "Submitting…" : "Submit request"}
      </Button>
    </form>
  );
}

function CatalogFieldInput({ field }: { field: CatalogFormField }) {
  const id = `fv-${field.name}`;
  const name = `fv.${field.name}`;
  return (
    <div className="space-y-1">
      <input type="hidden" name={`ft.${field.name}`} value={field.type} />
      <label htmlFor={id} className="text-sm font-medium">
        {field.title}
        {field.required ? " (required)" : ""}
      </label>
      {field.description ? (
        <p className="text-xs text-muted-foreground">{field.description}</p>
      ) : null}
      {field.enumValues ? (
        <Select id={id} name={name} required={field.required} defaultValue={field.enumValues[0]}>
          {field.enumValues.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </Select>
      ) : field.type === "boolean" ? (
        <Select id={id} name={name} required={field.required} defaultValue="false">
          <option value="false">false</option>
          <option value="true">true</option>
        </Select>
      ) : field.type === "integer" || field.type === "number" ? (
        <Input
          id={id}
          name={name}
          type="number"
          step={field.type === "integer" ? "1" : "any"}
          required={field.required}
        />
      ) : field.format === "date" ? (
        <Input id={id} name={name} type="date" required={field.required} />
      ) : field.format === "email" ? (
        <Input id={id} name={name} type="email" required={field.required} />
      ) : (field.maxLength ?? 0) > 200 ? (
        <Textarea id={id} name={name} required={field.required} maxLength={field.maxLength} />
      ) : (
        <Input
          id={id}
          name={name}
          required={field.required}
          maxLength={field.maxLength}
          autoComplete="off"
        />
      )}
    </div>
  );
}
