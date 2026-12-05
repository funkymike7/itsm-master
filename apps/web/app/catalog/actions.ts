"use server";

import { redirect } from "next/navigation";

import { createRequest, formatApiError, transitionRequest } from "@/lib/api";
import { formValuesFromFormData } from "@/lib/catalog-form";
import { readSession } from "@/lib/cookies";
import { requestTransitionNeedsReason } from "@/lib/request-transitions";

async function requireToken(fallback: string): Promise<string> {
  const session = await readSession();
  if (!session?.access_token) {
    redirect(fallback);
  }
  return session.access_token;
}

export async function createRequestAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const offeringId = String(formData.get("offering_id") ?? "").trim();
  const token = await requireToken(offeringId ? `/catalog/${offeringId}` : "/catalog");
  const summary = String(formData.get("summary") ?? "").trim();
  const entitlement = String(formData.get("entitlement") ?? "").trim();
  if (!summary || !offeringId) {
    return { error: "Summary and offering are required." };
  }
  const formValues = formValuesFromFormData(formData);
  delete formValues.tenant_id;
  const result = await createRequest(token, {
    summary,
    offering_id: offeringId,
    ...(Object.keys(formValues).length > 0 ? { form_values: formValues } : {}),
    ...(entitlement ? { entitlement } : {}),
  });
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/catalog/requests/${result.data.id}`);
}

export async function transitionRequestAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const id = String(formData.get("id") ?? "").trim();
  const token = await requireToken(id ? `/catalog/requests/${id}` : "/catalog/requests");
  const to = String(formData.get("to") ?? "").trim();
  const reason = String(formData.get("reason") ?? "").trim();
  if (!id || !to) {
    return { error: "Transition is missing required fields." };
  }
  if (requestTransitionNeedsReason(to) && !reason) {
    return { error: "A reason is required for this transition." };
  }
  const result = await transitionRequest(token, id, {
    to,
    ...(reason ? { reason } : {}),
  });
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/catalog/requests/${id}`);
}
