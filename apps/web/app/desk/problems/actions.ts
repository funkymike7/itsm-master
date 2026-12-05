"use server";

import { redirect } from "next/navigation";

import {
  createProblem,
  formatApiError,
  linkProblemIncident,
  patchProblem,
  transitionProblem,
} from "@/lib/api";
import { readSession } from "@/lib/cookies";
import {
  linesToList,
  problemTransitionNeedsCause,
  problemTransitionNeedsReason,
} from "@/lib/problem-states";

async function requireToken(): Promise<string> {
  const session = await readSession();
  if (!session?.access_token) {
    redirect("/desk/problems");
  }
  return session.access_token;
}

export async function createProblemAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const token = await requireToken();
  const summary = String(formData.get("summary") ?? "").trim();
  const description = String(formData.get("description") ?? "").trim();
  const source = String(formData.get("source") ?? "").trim();
  const serviceId = String(formData.get("service_id") ?? "").trim();
  const configurationItemId = String(formData.get("configuration_item_id") ?? "").trim();
  const workaround = String(formData.get("workaround") ?? "").trim();
  const evidence = linesToList(String(formData.get("evidence") ?? ""));
  const hypotheses = linesToList(String(formData.get("hypotheses") ?? ""));
  const incidentIds = linesToList(String(formData.get("incident_ids") ?? ""));
  if (!summary) {
    return { error: "Summary is required." };
  }
  const result = await createProblem(token, {
    summary,
    ...(source ? { source } : {}),
    ...(description ? { description } : {}),
    ...(serviceId ? { service_id: serviceId } : {}),
    ...(configurationItemId ? { configuration_item_id: configurationItemId } : {}),
    ...(workaround ? { workaround } : {}),
    ...(evidence.length ? { evidence } : {}),
    ...(hypotheses.length ? { hypotheses } : {}),
    ...(incidentIds.length ? { incident_ids: incidentIds } : {}),
  });
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/problems/${result.data.id}`);
}

export async function updateProblemAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const token = await requireToken();
  const id = String(formData.get("id") ?? "").trim();
  const version = Number(formData.get("record_version"));
  const summary = String(formData.get("summary") ?? "").trim();
  const description = String(formData.get("description") ?? "").trim();
  const serviceId = String(formData.get("service_id") ?? "").trim();
  const configurationItemId = String(formData.get("configuration_item_id") ?? "").trim();
  const workaround = String(formData.get("workaround") ?? "").trim();
  const confirmedCause = String(formData.get("confirmed_cause") ?? "").trim();
  const evidence = linesToList(String(formData.get("evidence") ?? ""));
  const hypotheses = linesToList(String(formData.get("hypotheses") ?? ""));
  if (!id || Number.isNaN(version)) {
    return { error: "Update is missing required fields." };
  }
  if (!summary) {
    return { error: "Summary is required." };
  }
  const result = await patchProblem(
    token,
    id,
    {
      summary,
      description: description || null,
      service_id: serviceId || null,
      configuration_item_id: configurationItemId || null,
      workaround: workaround || null,
      confirmed_cause: confirmedCause || null,
      evidence,
      hypotheses,
    },
    version,
  );
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/problems/${id}`);
}

export async function transitionProblemAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const token = await requireToken();
  const id = String(formData.get("id") ?? "").trim();
  const to = String(formData.get("to") ?? "").trim();
  const reason = String(formData.get("reason") ?? "").trim();
  const confirmedCause = String(formData.get("confirmed_cause") ?? "").trim();
  const current = String(formData.get("current_state") ?? "");
  const existingCause = String(formData.get("existing_cause") ?? "");
  if (!id || !to) {
    return { error: "Transition is missing required fields." };
  }
  if (problemTransitionNeedsReason(current, to) && !reason) {
    return { error: "A reason is required for this transition." };
  }
  if (problemTransitionNeedsCause(to, existingCause) && !confirmedCause) {
    return { error: "Confirmed cause is required to record a known error." };
  }
  const result = await transitionProblem(token, id, {
    to,
    ...(reason ? { reason } : {}),
    ...(confirmedCause ? { confirmed_cause: confirmedCause } : {}),
  });
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/problems/${id}`);
}

export async function linkIncidentAction(
  _prev: { error?: string } | null,
  formData: FormData,
): Promise<{ error?: string }> {
  const token = await requireToken();
  const id = String(formData.get("id") ?? "").trim();
  const incidentId = String(formData.get("incident_id") ?? "").trim();
  if (!id || !incidentId) {
    return { error: "Incident id is required." };
  }
  const result = await linkProblemIncident(token, id, incidentId);
  if (!result.ok) {
    return { error: formatApiError(result) };
  }
  redirect(`/desk/problems/${id}`);
}
