"use server";

import { redirect } from "next/navigation";

import {
  createChange,
  formatApiError,
  linkChangeIncident,
  patchChange,
  transitionChange,
} from "@/lib/api";
import {
  changeTransitionNeedsReason,
  changeTransitionNeedsReview,
  standardRequiresModel,
} from "@/lib/change-transitions";
import { readSession } from "@/lib/cookies";
import type { ChangeRecordCreate, ChangeRecordPatch } from "@/lib/types";

async function requireToken(fallback: string): Promise<string> {
  const session = await readSession();
  if (!session?.access_token) {
    redirect(fallback);
  }
  return session.access_token;
}

function csvList(raw: string): string[] {
  return raw
    .split(/[\n,]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function optionalText(raw: FormDataEntryValue | null): string | undefined {
  const value = String(raw ?? "").trim();
  return value ? value : undefined;
}

function optionalNullable(raw: FormDataEntryValue | null): string | null | undefined {
  if (raw === null) {
    return undefined;
  }
  const value = String(raw).trim();
  return value ? value : null;
}

function datetimeToIso(raw: FormDataEntryValue | null): string | null | undefined {
  if (raw === null) {
    return undefined;
  }
  const value = String(raw).trim();
  if (!value) {
    return null;
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return undefined;
  }
  return parsed.toISOString();
}

function fieldsFromForm(formData: FormData, { patch }: { patch: boolean }): ChangeRecordCreate {
  const summary = String(formData.get("summary") ?? "").trim();
  const change_type = String(formData.get("change_type") ?? "").trim();
  const description = optionalText(formData.get("description"));
  const risk = optionalText(formData.get("risk"));
  const impact = optionalText(formData.get("impact"));
  const urgency = optionalText(formData.get("urgency"));
  const change_model = optionalText(formData.get("change_model"));
  const service_id = optionalText(formData.get("service_id"));
  const implementation_plan = optionalText(formData.get("implementation_plan"));
  const test_plan = optionalText(formData.get("test_plan"));
  const recovery_plan = optionalText(formData.get("recovery_plan"));
  const affected_services = csvList(String(formData.get("affected_services") ?? ""));
  const affected_cis = csvList(String(formData.get("affected_cis") ?? ""));
  const incident_ids = csvList(String(formData.get("incident_ids") ?? ""));
  const window_start = datetimeToIso(formData.get("window_start"));
  const window_end = datetimeToIso(formData.get("window_end"));
  const body: ChangeRecordCreate = {
    summary,
    change_type,
    ...(description ? { description } : {}),
    ...(risk ? { risk } : {}),
    ...(impact ? { impact } : {}),
    ...(urgency ? { urgency } : {}),
    ...(change_model ? { change_model } : {}),
    ...(service_id ? { service_id } : {}),
    ...(implementation_plan ? { implementation_plan } : {}),
    ...(test_plan ? { test_plan } : {}),
    ...(recovery_plan ? { recovery_plan } : {}),
    ...(affected_services.length ? { affected_services } : {}),
    ...(affected_cis.length ? { affected_cis } : {}),
    ...(incident_ids.length ? { incident_ids } : {}),
  };
  if (window_start !== undefined) {
    body.window_start = window_start;
  }
  if (window_end !== undefined) {
    body.window_end = window_end;
  }
  if (patch) {
    delete (body as { change_type?: string }).change_type;
  }
  return body;
}

export async function createChangeAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const token = await requireToken("/desk/changes/new");
  const body = fieldsFromForm(formData, { patch: false });
  if (!body.summary || !body.change_type) {
    return { error: "Summary and change type are required." };
  }
  if (standardRequiresModel(body.change_type) && !body.change_model) {
    return { error: "Standard changes require a documented change model." };
  }
  const result = await createChange(token, body);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/changes/${result.data.id}`);
}

export async function updateChangeAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const id = String(formData.get("id") ?? "").trim();
  const token = await requireToken(id ? `/desk/changes/${id}/edit` : "/desk/changes");
  const version = Number(formData.get("record_version"));
  if (!id || Number.isNaN(version)) {
    return { error: "Edit is missing required fields." };
  }
  const created = fieldsFromForm(formData, { patch: true });
  if (!created.summary) {
    return { error: "Summary is required." };
  }
  const changeType = String(formData.get("change_type") ?? "").trim();
  if (standardRequiresModel(changeType) && !created.change_model) {
    return { error: "Standard changes require a documented change model." };
  }
  const patch: ChangeRecordPatch = {
    summary: created.summary,
    description: optionalNullable(formData.get("description")) ?? null,
    risk: created.risk,
    impact: created.impact,
    urgency: created.urgency,
    change_model: optionalNullable(formData.get("change_model")) ?? null,
    service_id: optionalNullable(formData.get("service_id")) ?? null,
    affected_services: created.affected_services ?? [],
    affected_cis: created.affected_cis ?? [],
    window_start: created.window_start ?? null,
    window_end: created.window_end ?? null,
    implementation_plan: optionalNullable(formData.get("implementation_plan")) ?? null,
    test_plan: optionalNullable(formData.get("test_plan")) ?? null,
    recovery_plan: optionalNullable(formData.get("recovery_plan")) ?? null,
  };
  const result = await patchChange(token, id, patch, version);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/changes/${id}`);
}

export async function transitionChangeAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const id = String(formData.get("id") ?? "").trim();
  const token = await requireToken(id ? `/desk/changes/${id}` : "/desk/changes");
  const to = String(formData.get("to") ?? "").trim();
  const reason = String(formData.get("reason") ?? "").trim();
  const review = String(formData.get("post_implementation_review") ?? "").trim();
  if (!id || !to) {
    return { error: "Transition is missing required fields." };
  }
  if (changeTransitionNeedsReason(to) && !reason) {
    return { error: "A reason is required for this transition." };
  }
  if (changeTransitionNeedsReview(to) && !review) {
    return { error: "Post-implementation review is required." };
  }
  const result = await transitionChange(token, id, {
    to,
    ...(reason ? { reason } : {}),
    ...(review ? { post_implementation_review: review } : {}),
  });
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/changes/${id}`);
}

export async function linkChangeIncidentAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const id = String(formData.get("id") ?? "").trim();
  const token = await requireToken(id ? `/desk/changes/${id}` : "/desk/changes");
  const incidentId = String(formData.get("incident_id") ?? "").trim();
  if (!id || !incidentId) {
    return { error: "Incident id is required." };
  }
  const result = await linkChangeIncident(token, id, incidentId);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/changes/${id}`);
}
