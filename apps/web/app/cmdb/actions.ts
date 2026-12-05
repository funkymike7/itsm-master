"use server";

import { redirect } from "next/navigation";

import {
  createCmdbItem,
  createCmdbRelationship,
  formatApiError,
  patchCmdbItem,
} from "@/lib/api";
import { CI_CLASSES, LIFECYCLES, RECONCILIATION_STATUSES } from "@/lib/cmdb";
import { readSession } from "@/lib/cookies";

async function requireToken(): Promise<string> {
  const session = await readSession();
  if (!session?.access_token) {
    redirect("/cmdb");
  }
  return session.access_token;
}

function optionalText(formData: FormData, key: string): string | undefined {
  const value = String(formData.get(key) ?? "").trim();
  return value ? value : undefined;
}

export type CmdbItemFormState = {
  error?: string;
  values?: {
    name: string;
    ci_class: string;
    external_id: string;
    source: string;
    environment: string;
    owner: string;
    lifecycle: string;
    version: string;
    confidence: string;
    reconciliation_status: string;
  };
};

function formValues(formData: FormData): NonNullable<CmdbItemFormState["values"]> {
  return {
    name: String(formData.get("name") ?? ""),
    ci_class: String(formData.get("ci_class") ?? ""),
    external_id: String(formData.get("external_id") ?? ""),
    source: String(formData.get("source") ?? "manual"),
    environment: String(formData.get("environment") ?? ""),
    owner: String(formData.get("owner") ?? ""),
    lifecycle: String(formData.get("lifecycle") ?? "in_service"),
    version: String(formData.get("version") ?? ""),
    confidence: String(formData.get("confidence") ?? "1"),
    reconciliation_status: String(formData.get("reconciliation_status") ?? "ok"),
  };
}

function readItemFields(formData: FormData): {
  error?: string;
  values: NonNullable<CmdbItemFormState["values"]>;
  body?: {
    name: string;
    ci_class: string;
    external_id: string;
    source?: string;
    environment?: string;
    owner?: string;
    lifecycle?: string;
    version?: string;
    confidence?: number;
    reconciliation_status?: string;
  };
} {
  const values = formValues(formData);
  const name = values.name.trim();
  const ci_class = values.ci_class.trim();
  const external_id = values.external_id.trim();
  if (!name || !ci_class || !external_id) {
    return { error: "Name, class, and external id are required.", values };
  }
  if (!(CI_CLASSES as readonly string[]).includes(ci_class)) {
    return { error: "ci_class is not a known lab class.", values };
  }
  const lifecycle = optionalText(formData, "lifecycle");
  if (lifecycle && !(LIFECYCLES as readonly string[]).includes(lifecycle)) {
    return { error: "lifecycle is invalid.", values };
  }
  const reconciliation_status = optionalText(formData, "reconciliation_status");
  if (
    reconciliation_status &&
    !(RECONCILIATION_STATUSES as readonly string[]).includes(reconciliation_status)
  ) {
    return { error: "reconciliation_status is invalid.", values };
  }
  const confidenceRaw = values.confidence.trim();
  let confidence: number | undefined;
  if (confidenceRaw) {
    confidence = Number(confidenceRaw);
    if (!Number.isFinite(confidence)) {
      return { error: "confidence must be a number.", values };
    }
  }
  return {
    values,
    body: {
      name,
      ci_class,
      external_id,
      source: optionalText(formData, "source") ?? "manual",
      environment: optionalText(formData, "environment"),
      owner: optionalText(formData, "owner"),
      lifecycle: lifecycle ?? "in_service",
      version: optionalText(formData, "version"),
      confidence,
      reconciliation_status: reconciliation_status ?? "ok",
    },
  };
}

export async function createCmdbItemAction(
  _prev: CmdbItemFormState | null,
  formData: FormData,
): Promise<CmdbItemFormState> {
  const token = await requireToken();
  const parsed = readItemFields(formData);
  if (parsed.error || !parsed.body) {
    return { error: parsed.error, values: parsed.values };
  }
  const result = await createCmdbItem(token, parsed.body);
  if (!result.ok) {
    return { error: formatApiError(result), values: parsed.values };
  }
  redirect(`/cmdb/${result.data.id}`);
}

export async function updateCmdbItemAction(
  _prev: CmdbItemFormState | null,
  formData: FormData,
): Promise<CmdbItemFormState> {
  const token = await requireToken();
  const id = String(formData.get("id") ?? "");
  const version = Number(formData.get("record_version"));
  if (!id || Number.isNaN(version)) {
    return { error: "Edit is missing required fields.", values: formValues(formData) };
  }
  const parsed = readItemFields(formData);
  if (parsed.error || !parsed.body) {
    return { error: parsed.error, values: parsed.values };
  }
  const result = await patchCmdbItem(token, id, parsed.body, version);
  if (!result.ok) {
    return { error: formatApiError(result), values: parsed.values };
  }
  redirect(`/cmdb/${id}`);
}

export async function markCmdbItemStaleAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const token = await requireToken();
  const id = String(formData.get("id") ?? "");
  const version = Number(formData.get("record_version"));
  if (!id || Number.isNaN(version)) {
    return { error: "Stale flag is missing required fields." };
  }
  const result = await patchCmdbItem(token, id, { lifecycle: "stale" }, version);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/cmdb/${id}`);
}

export async function createCmdbRelationshipAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const token = await requireToken();
  const from_item_id = String(formData.get("from_item_id") ?? "").trim();
  const to_item_id = String(formData.get("to_item_id") ?? "").trim();
  const rel_type = String(formData.get("rel_type") ?? "").trim();
  if (!from_item_id || !to_item_id || !rel_type) {
    return { error: "From item, to item, and relationship type are required." };
  }
  if (from_item_id === to_item_id) {
    return { error: "A configuration item cannot relate to itself." };
  }
  const result = await createCmdbRelationship(token, {
    from_item_id,
    to_item_id,
    rel_type,
    source: "manual",
  });
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/cmdb/${from_item_id}`);
}
